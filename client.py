import socket
import json
import struct
import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

BUFFER_SIZE = 4096

class FileShareClient:
    def __init__(self, root):
        self.root = root
        self.root.title("Python File Share Client")
        self.root.geometry("800x600")
        
        self.sock = None
        self.current_path = ""
        self.connected = False
        
        self._setup_ui()
        
    def _setup_ui(self):
        # --- Connection Frame ---
        conn_frame = ttk.LabelFrame(self.root, text="Connection Settings", padding=10)
        conn_frame.pack(fill="x", padx=10, pady=5)
        
        ttk.Label(conn_frame, text="Server IP:").grid(row=0, column=0, sticky="w")
        self.ip_var = tk.StringVar(value="127.0.0.1")
        ttk.Entry(conn_frame, textvariable=self.ip_var).grid(row=0, column=1, padx=5)
        
        ttk.Label(conn_frame, text="Port:").grid(row=0, column=2, sticky="w")
        self.port_var = tk.IntVar(value=5000)
        ttk.Entry(conn_frame, textvariable=self.port_var, width=10).grid(row=0, column=3, padx=5)
        
        ttk.Label(conn_frame, text="Password:").grid(row=0, column=4, sticky="w")
        self.pass_var = tk.StringVar()
        ttk.Entry(conn_frame, textvariable=self.pass_var, show="*").grid(row=0, column=5, padx=5)
        
        self.connect_btn = ttk.Button(conn_frame, text="Connect", command=self.toggle_connection)
        self.connect_btn.grid(row=0, column=6, padx=10)

        # --- Navigation Bar ---
        nav_frame = ttk.Frame(self.root)
        nav_frame.pack(fill="x", padx=10, pady=5)
        
        self.up_btn = ttk.Button(nav_frame, text="Up", command=self.go_up, state="disabled")
        self.up_btn.pack(side="left")
        
        self.path_var = tk.StringVar(value="Not Connected")
        self.path_entry = ttk.Entry(nav_frame, textvariable=self.path_var, state="readonly")
        self.path_entry.pack(side="left", fill="x", expand=True, padx=5)
        
        self.refresh_btn = ttk.Button(nav_frame, text="Refresh", command=self.refresh_current_view, state="disabled")
        self.refresh_btn.pack(side="left")

        # --- File Browser ---
        browser_frame = ttk.Frame(self.root)
        browser_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        columns = ("name", "size", "type")
        self.tree = ttk.Treeview(browser_frame, columns=columns, show="headings", selectmode="browse")
        self.tree.heading("name", text="Name")
        self.tree.heading("size", text="Size")
        self.tree.heading("type", text="Type")
        
        self.tree.column("name", width=400)
        self.tree.column("size", width=100)
        self.tree.column("type", width=100)
        
        scrollbar = ttk.Scrollbar(browser_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Events
        self.tree.bind("<Double-1>", self.on_double_click)
        self.tree.bind("<Button-3>", self.show_context_menu) # Right click
        
        # Context Menu
        self.context_menu = tk.Menu(self.root, tearoff=0)
        self.context_menu.add_command(label="Download", command=self.download_selected)

        # Status Bar
        self.status_var = tk.StringVar(value="Ready")
        self.status_bar = ttk.Label(self.root, textvariable=self.status_var, relief="sunken", anchor="w")
        self.status_bar.pack(fill="x", side="bottom")

    def toggle_connection(self):
        if not self.connected:
            self.connect()
        else:
            self.disconnect()

    def connect(self):
        ip = self.ip_var.get()
        port = self.port_var.get()
        password = self.pass_var.get()
        
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.settimeout(5) # Connection timeout
            self.sock.connect((ip, port))
            self.sock.settimeout(None) # Reset timeout for operations
            
            # Auth
            self.send_json({'cmd': 'AUTH', 'password': password})
            resp = self.recv_json()
            
            if resp and resp.get('status') == 'ok':
                self.connected = True
                self.connect_btn.config(text="Disconnect")
                self.up_btn.config(state="normal")
                self.refresh_btn.config(state="normal")
                self.status_var.set("Connected")
                self.load_drives()
            else:
                messagebox.showerror("Error", resp.get('msg', 'Authentication failed'))
                self.disconnect()
                
        except Exception as e:
            messagebox.showerror("Connection Error", str(e))
            self.disconnect()

    def disconnect(self):
        if self.sock:
            try:
                self.sock.close()
            except:
                pass
        self.sock = None
        self.connected = False
        self.connect_btn.config(text="Connect")
        self.up_btn.config(state="disabled")
        self.refresh_btn.config(state="disabled")
        self.tree.delete(*self.tree.get_children())
        self.path_var.set("Not Connected")
        self.status_var.set("Disconnected")

    def send_json(self, data):
        json_data = json.dumps(data).encode('utf-8')
        self.sock.sendall(struct.pack('>I', len(json_data)) + json_data)

    def recv_json(self):
        try:
            raw_len = self._recv_all(4)
            if not raw_len: return None
            msg_len = struct.unpack('>I', raw_len)[0]
            raw_data = self._recv_all(msg_len)
            if not raw_data: return None
            return json.loads(raw_data.decode('utf-8'))
        except Exception as e:
            self.status_var.set(f"Network Error: {e}")
            return None

    def _recv_all(self, n):
        data = b''
        while len(data) < n:
            packet = self.sock.recv(n - len(data))
            if not packet: return None
            data += packet
        return data

    def load_drives(self):
        self.current_path = ""
        self.path_var.set("My Computer")
        self.send_json({'cmd': 'LIST_DRIVES'})
        resp = self.recv_json()
        if resp and resp.get('status') == 'ok':
            self.populate_tree(resp['data'])
        else:
            self.status_var.set("Failed to load drives")

    def list_dir(self, path):
        self.status_var.set(f"Loading {path}...")
        self.root.update()
        
        self.send_json({'cmd': 'LIST_DIR', 'path': path})
        resp = self.recv_json()
        
        if resp and resp.get('status') == 'ok':
            self.current_path = path
            self.path_var.set(path)
            self.populate_tree(resp['data'])
            self.status_var.set(f"Loaded {path}")
        else:
            messagebox.showerror("Error", resp.get('msg', 'Failed to list directory'))
            self.status_var.set("Error loading directory")

    def populate_tree(self, items):
        self.tree.delete(*self.tree.get_children())
        for item in items:
            # Format size
            size_str = ""
            if not item.get('is_dir', False) and 'size' in item:
                size = item['size']
                for unit in ['B', 'KB', 'MB', 'GB']:
                    if size < 1024:
                        size_str = f"{size:.2f} {unit}"
                        break
                    size /= 1024
            
            icon = "📁" if item.get('is_dir') or item.get('type') == 'drive' else "📄"
            i_type = "Dir" if item.get('is_dir') or item.get('type') == 'drive' else "File"
            
            # Store full path in values or tags? 
            # Ideally items should have 'path'. If not (drives), name is path.
            full_path = item.get('path', item.get('name'))
            
            self.tree.insert("", "end", values=(f"{icon} {item['name']}", size_str, i_type), tags=(full_path,))

    def on_double_click(self, event):
        item_id = self.tree.selection()[0]
        item_vals = self.tree.item(item_id, "values")
        full_path = self.tree.item(item_id, "tags")[0]
        
        is_dir = item_vals[2] == "Dir"
        
        if is_dir:
            self.list_dir(full_path)

    def go_up(self):
        if not self.current_path:
            return # Already at drives root
            
        parent = os.path.dirname(self.current_path)
        if parent == self.current_path: # Root of drive (e.g. C:\)
            self.load_drives()
        else:
            self.list_dir(parent)

    def refresh_current_view(self):
        if not self.current_path:
            self.load_drives()
        else:
            self.list_dir(self.current_path)

    def show_context_menu(self, event):
        item_id = self.tree.identify_row(event.y)
        if item_id:
            self.tree.selection_set(item_id)
            vals = self.tree.item(item_id, "values")
            if vals[2] == "File": # Only allow download for files
                self.context_menu.post(event.x_root, event.y_root)

    def download_selected(self):
        item_id = self.tree.selection()[0]
        full_path = self.tree.item(item_id, "tags")[0]
        item_vals = self.tree.item(item_id, "values")
        filename = item_vals[0].split(" ", 1)[1] # Remove icon
        
        save_path = filedialog.asksaveasfilename(initialfile=filename)
        if save_path:
            self.download_file(full_path, save_path)

    def download_file(self, remote_path, local_path):
        self.status_var.set(f"Downloading {remote_path}...")
        self.root.update()
        
        self.send_json({'cmd': 'DOWNLOAD', 'path': remote_path})
        
        # Get metadata
        resp = self.recv_json()
        if not resp or resp.get('status') != 'ok':
            messagebox.showerror("Error", resp.get('msg', 'Download failed init'))
            return
            
        file_size = resp['size']
        received = 0
        
        try:
            with open(local_path, 'wb') as f:
                while received < file_size:
                    chunk_size = min(BUFFER_SIZE, file_size - received)
                    data = self.sock.recv(chunk_size)
                    if not data:
                        break
                    f.write(data)
                    received += len(data)
                    
            if received == file_size:
                messagebox.showinfo("Success", "File downloaded successfully!")
                self.status_var.set("Download complete")
            else:
                messagebox.showwarning("Warning", "File download incomplete")
                
        except Exception as e:
            messagebox.showerror("Error", f"Download error: {e}")
            self.status_var.set("Download error")

if __name__ == "__main__":
    root = tk.Tk()
    app = FileShareClient(root)
    root.mainloop()
