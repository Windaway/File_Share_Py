import socket
import threading
import json
import os
import struct
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import string

# Configuration
BUFFER_SIZE = 4096
DEFAULT_PORT = 5000

class FileShareServer:
    def __init__(self, root):
        self.root = root
        self.root.title("Python File Share Server")
        self.root.geometry("500x400")
        
        self.server_socket = None
        self.is_running = False
        self.clients = []
        
        self._setup_ui()
        
    def _setup_ui(self):
        # Control Frame
        control_frame = ttk.LabelFrame(self.root, text="Server Configuration", padding=10)
        control_frame.pack(fill="x", padx=10, pady=5)
        
        # IP Address (Display only)
        ttk.Label(control_frame, text="Host IP:").grid(row=0, column=0, sticky="w")
        self.ip_var = tk.StringVar(value=self.get_local_ip())
        ttk.Entry(control_frame, textvariable=self.ip_var, state="readonly").grid(row=0, column=1, padx=5, pady=5)
        
        # Port
        ttk.Label(control_frame, text="Port:").grid(row=0, column=2, sticky="w")
        self.port_var = tk.IntVar(value=DEFAULT_PORT)
        ttk.Entry(control_frame, textvariable=self.port_var, width=10).grid(row=0, column=3, padx=5, pady=5)
        
        # Password
        ttk.Label(control_frame, text="Password:").grid(row=1, column=0, sticky="w")
        self.password_var = tk.StringVar(value="123456")
        ttk.Entry(control_frame, textvariable=self.password_var, show="*").grid(row=1, column=1, padx=5, pady=5)
        
        # Buttons
        self.start_btn = ttk.Button(control_frame, text="Start Server", command=self.start_server)
        self.start_btn.grid(row=1, column=2, columnspan=2, sticky="ew", padx=5)
        
        self.stop_btn = ttk.Button(control_frame, text="Stop Server", command=self.stop_server, state="disabled")
        self.stop_btn.grid(row=2, column=2, columnspan=2, sticky="ew", padx=5)
        
        # Log Area
        log_frame = ttk.LabelFrame(self.root, text="Server Logs", padding=10)
        log_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        self.log_area = scrolledtext.ScrolledText(log_frame, state="disabled", height=10)
        self.log_area.pack(fill="both", expand=True)
        
    def get_local_ip(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            return "127.0.0.1"

    def log(self, message):
        self.log_area.config(state="normal")
        self.log_area.insert("end", message + "\n")
        self.log_area.see("end")
        self.log_area.config(state="disabled")

    def start_server(self):
        port = self.port_var.get()
        password = self.password_var.get()
        
        if not password:
            messagebox.showerror("Error", "Password cannot be empty")
            return
            
        try:
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.bind(("0.0.0.0", port))
            self.server_socket.listen(5)
            self.is_running = True
            
            self.start_btn.config(state="disabled")
            self.stop_btn.config(state="normal")
            self.log(f"Server started on port {port}")
            
            threading.Thread(target=self.accept_clients, daemon=True).start()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to start server: {e}")

    def stop_server(self):
        self.is_running = False
        if self.server_socket:
            self.server_socket.close()
        
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.log("Server stopped")

    def accept_clients(self):
        while self.is_running:
            try:
                client_sock, addr = self.server_socket.accept()
                self.log(f"New connection from {addr}")
                threading.Thread(target=self.handle_client, args=(client_sock,), daemon=True).start()
            except OSError:
                break
            except Exception as e:
                self.log(f"Error accepting client: {e}")

    def send_json(self, sock, data):
        json_data = json.dumps(data).encode('utf-8')
        # Send length (4 bytes) + data
        sock.sendall(struct.pack('>I', len(json_data)) + json_data)

    def recv_json(self, sock):
        # Read length (4 bytes)
        raw_len = self._recv_all(sock, 4)
        if not raw_len:
            return None
        msg_len = struct.unpack('>I', raw_len)[0]
        # Read data
        raw_data = self._recv_all(sock, msg_len)
        if not raw_data:
            return None
        return json.loads(raw_data.decode('utf-8'))

    def _recv_all(self, sock, n):
        data = b''
        while len(data) < n:
            packet = sock.recv(n - len(data))
            if not packet:
                return None
            data += packet
        return data

    def handle_client(self, sock):
        authenticated = False
        try:
            while self.is_running:
                req = self.recv_json(sock)
                if not req:
                    break
                
                cmd = req.get('cmd')
                
                if cmd == 'AUTH':
                    if req.get('password') == self.password_var.get():
                        authenticated = True
                        self.send_json(sock, {'status': 'ok', 'msg': 'Authenticated'})
                        self.log("Client authenticated successfully")
                    else:
                        self.send_json(sock, {'status': 'error', 'msg': 'Invalid password'})
                        self.log("Client failed authentication")
                
                elif not authenticated:
                    self.send_json(sock, {'status': 'error', 'msg': 'Not authenticated'})
                
                elif cmd == 'LIST_DRIVES':
                    drives = self.get_drives()
                    self.send_json(sock, {'status': 'ok', 'data': drives})
                    
                elif cmd == 'LIST_DIR':
                    path = req.get('path')
                    try:
                        items = self.list_directory(path)
                        self.send_json(sock, {'status': 'ok', 'data': items})
                    except Exception as e:
                        self.send_json(sock, {'status': 'error', 'msg': str(e)})
                        
                elif cmd == 'DOWNLOAD':
                    path = req.get('path')
                    self.send_file(sock, path)
                    
        except Exception as e:
            self.log(f"Client disconnected error: {e}")
        finally:
            sock.close()
            self.log("Client disconnected")

    def get_drives(self):
        drives = []
        if os.name == 'nt':
            # Windows
            for letter in string.ascii_uppercase:
                drive = f"{letter}:\\"
                if os.path.exists(drive):
                    drives.append({'name': drive, 'type': 'drive'})
        else:
            # Unix-like
            drives.append({'name': '/', 'type': 'drive'})
        return drives

    def list_directory(self, path):
        items = []
        with os.scandir(path) as it:
            for entry in it:
                try:
                    items.append({
                        'name': entry.name,
                        'path': entry.path,
                        'is_dir': entry.is_dir(),
                        'size': entry.stat().st_size if not entry.is_dir() else 0
                    })
                except PermissionError:
                    continue
        # Sort directories first, then files
        items.sort(key=lambda x: (not x['is_dir'], x['name'].lower()))
        return items

    def send_file(self, sock, path):
        try:
            file_size = os.path.getsize(path)
            # Send metadata first
            self.send_json(sock, {'status': 'ok', 'size': file_size})
            
            # Send file content
            with open(path, 'rb') as f:
                while True:
                    data = f.read(BUFFER_SIZE)
                    if not data:
                        break
                    sock.sendall(data)
            self.log(f"Sent file: {path}")
        except Exception as e:
            self.send_json(sock, {'status': 'error', 'msg': str(e)})
            self.log(f"Error sending file {path}: {e}")

if __name__ == "__main__":
    root = tk.Tk()
    app = FileShareServer(root)
    root.mainloop()
