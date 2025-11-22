import socket
import threading
import tkinter as tk
from tkinter import simpledialog, messagebox, ttk
from datetime import datetime
import platform
import select
import time

# Optional: use winsound on Windows for nicer notification
try:
    if platform.system() == "Windows":
        import winsound
    else:
        winsound = None
except:
    winsound = None

HOST = "127.0.0.1"
PORT = 5000

# Global client socket
client = None
connected = False

# ---------- UI helpers ----------
def rounded_rect(canvas, x1, y1, x2, y2, r=10, **kwargs):
    """Draw rounded rectangle on canvas and return id group (creates polygon + arcs)."""
    points = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1
    ]
    # Using create_polygon with smooth to approximate rounded rect
    return canvas.create_polygon(points, smooth=True, **kwargs)


class ChatUI:
    def __init__(self, root, username):
        self.root = root
        self.username = username
        self.receive_queue = []
        self.after_id = None

        root.title(f"Chat — {username}")
        root.geometry("600x500")  # Set initial size
        root.configure(bg="#E0E0E0")  # ash background

        # Top frame (optional header)
        header = tk.Frame(root, bg="#2E4053", height=56)
        header.pack(fill=tk.X)
        tk.Label(header, text=f" Logged in as {username} ", bg="#2E4053", fg="white",
                 font=("Segoe UI", 11, "bold")).pack(side=tk.LEFT, padx=12, pady=12)

        # Main frame for messages with scrollbar
        main_frame = tk.Frame(root, bg="#E0E0E0")
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(8, 4))

        # Create a Text widget for messages (much more efficient than creating frames for each message)
        self.text_widget = tk.Text(main_frame, bg="#E0E0E0", font=("Segoe UI", 10), 
                                  wrap=tk.WORD, padx=10, pady=5, state=tk.DISABLED)
        scrollbar = ttk.Scrollbar(main_frame, orient=tk.VERTICAL, command=self.text_widget.yview)
        self.text_widget.configure(yscrollcommand=scrollbar.set)
        
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Configure tags for different message types
        self.text_widget.tag_configure("system", foreground="gray", font=("Segoe UI", 9, "italic"))
        self.text_widget.tag_configure("my_message", foreground="green", justify=tk.RIGHT)
        self.text_widget.tag_configure("other_message", foreground="blue", justify=tk.LEFT)
        self.text_widget.tag_configure("timestamp", foreground="darkgray", font=("Segoe UI", 8))

        # Bottom input area
        bottom = tk.Frame(root, bg="#E0E0E0")
        bottom.pack(fill=tk.X, padx=10, pady=8)

        # Recipient label
        self.recipient_var = tk.StringVar(value="ALL")
        tk.Label(bottom, text="To:", bg="#E0E0E0").pack(side=tk.LEFT, padx=(0,6))
        self.to_entry = ttk.Combobox(bottom, textvariable=self.recipient_var, values=["ALL"], width=10, state="readonly")
        self.to_entry.pack(side=tk.LEFT, padx=(0,8))

        # Multi-line Text input
        self.input_text = tk.Text(bottom, height=3, width=50, font=("Segoe UI", 10))
        self.input_text.pack(side=tk.LEFT, padx=(0,8), pady=2, fill=tk.X, expand=True)
        self.input_text.bind("<Shift-Return>", lambda e: None)
        self.input_text.bind("<Return>", self._on_enter_pressed)
        self.input_text.focus_set()  # Focus on input field

        # Send button
        send_btn = ttk.Button(bottom, text="Send", command=self.on_send_click, width=10)
        send_btn.pack(side=tk.RIGHT, padx=(5,0))

        # Status label
        self.status = tk.Label(root, text="Connected to server", bg="#E0E0E0", fg="darkgreen", font=("Segoe UI", 9))
        self.status.pack(fill=tk.X, padx=10, pady=(0,6))

        # Add welcome message
        self.add_system_message("Welcome to the chat! Start messaging...")
        
        # Start processing received messages
        self.process_received_messages()

    def add_system_message(self, text):
        """Add a system message to the chat"""
        self.text_widget.config(state=tk.NORMAL)
        timestamp = datetime.now().strftime("%H:%M")
        self.text_widget.insert(tk.END, f"[{timestamp}] ", "timestamp")
        self.text_widget.insert(tk.END, f"{text}\n", "system")
        self.text_widget.config(state=tk.DISABLED)
        self.text_widget.see(tk.END)

    def add_user_message(self, sender, text, is_me=False):
        """Add a user message to the chat"""
        self.text_widget.config(state=tk.NORMAL)
        timestamp = datetime.now().strftime("%H:%M")
        
        if is_me:
            # My message - aligned right
            self.text_widget.insert(tk.END, f"[{timestamp}] ", "timestamp")
            self.text_widget.insert(tk.END, f"{text}\n", "my_message")
        else:
            # Other's message
            self.text_widget.insert(tk.END, f"[{timestamp}] {sender}: ", "timestamp")
            self.text_widget.insert(tk.END, f"{text}\n", "other_message")
        
        self.text_widget.config(state=tk.DISABLED)
        self.text_widget.see(tk.END)

    def process_received_messages(self):
        """Process messages from the receive queue (non-blocking)"""
        while self.receive_queue:
            msg_type, data = self.receive_queue.pop(0)
            if msg_type == "MESSAGE":
                sender, text = data
                if sender != self.username:
                    self.add_user_message(sender, text, is_me=False)
                    self.show_notification()
            elif msg_type == "USER_JOINED":
                self.add_system_message(f"{data} joined the chat")
            elif msg_type == "USER_LEFT":
                self.add_system_message(f"{data} left the chat")
            elif msg_type == "USERLIST":
                users_list = data
                self.update_user_list(users_list)
            elif msg_type == "ERROR":
                self.add_system_message(f"Error: {data}")
        
        # Schedule next check
        self.after_id = self.root.after(100, self.process_received_messages)

    def on_send_click(self):
        text = self.input_text.get("1.0", tk.END).strip()
        if not text:
            return
        
        # Display own message immediately
        self.add_user_message(self.username, text, is_me=True)
        
        # Send to server
        global client, connected
        if connected and client:
            try:
                client.send(f"__MESSAGE__:{self.username}:{text}".encode('utf-8'))
                self.status.config(text="Message sent", fg="darkgreen")
            except Exception as e:
                self.status.config(text=f"Send failed: {e}", fg="red")
                connected = False
        else:
            self.status.config(text="Not connected to server", fg="red")

        self.input_text.delete("1.0", tk.END)

    def _on_enter_pressed(self, event):
        # Enter sends if not Shift+Enter
        if event.state & 0x0001:  # shift pressed
            return None
        self.on_send_click()
        return "break"

    def show_notification(self):
        # Simple notification
        try:
            if winsound:
                winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS)
            else:
                self.root.bell()
        except:
            try:
                self.root.bell()
            except:
                pass

    def update_user_list(self, users):
        # update combobox values; users is list of usernames
        vals = ["ALL"] + [u for u in users if u and u != self.username]
        self.to_entry['values'] = vals
        self.status.config(text=f"Users online: {len(users)}", fg="darkgreen")

    def queue_message(self, msg_type, data):
        """Add message to queue for processing in main thread"""
        self.receive_queue.append((msg_type, data))

    def cleanup(self):
        """Clean up when closing"""
        if self.after_id:
            self.root.after_cancel(self.after_id)


# ---------- Initialize connection and UI ----------
def connect_to_server():
    global client, connected
    try:
        client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        client.settimeout(0.5)  # Short timeout for non-blocking operations
        client.connect((HOST, PORT))
        connected = True
        return True
    except Exception as e:
        print(f"Connection failed: {e}")
        connected = False
        return False

# Get username first
root = tk.Tk()
root.withdraw()

if not connect_to_server():
    messagebox.showerror("Connection Error", f"Cannot connect to server at {HOST}:{PORT}")
    root.destroy()
    raise SystemExit("Connection failed")

username = simpledialog.askstring("Username", "Enter username:", parent=root)
if not username:
    if client:
        client.close()
    root.destroy()
    raise SystemExit("Username required")

# Send username to server
try:
    client.send(username.encode('utf-8'))
    
    # Wait for login response with timeout
    client.settimeout(2.0)
    response = client.recv(1024).decode('utf-8')
    
    if response == "__USERNAME_TAKEN__":
        messagebox.showerror("Username Taken", "This username is already taken. Please choose another.")
        client.close()
        root.destroy()
        raise SystemExit("Username taken")
    elif response != "__LOGIN_SUCCESS__":
        messagebox.showerror("Login Failed", "Failed to login to server")
        client.close()
        root.destroy()
        raise SystemExit("Login failed")
        
except socket.timeout:
    messagebox.showerror("Login Timeout", "Server did not respond to login request")
    client.close()
    root.destroy()
    raise SystemExit("Login timeout")
except Exception as e:
    messagebox.showerror("Connection Error", f"Error during login: {e}")
    if client:
        client.close()
    root.destroy()
    raise SystemExit("Login error")

# Set non-blocking mode for normal operation
client.setblocking(False)

# Create main UI
root.deiconify()
app = ChatUI(root, username)


# ---------- Networking receive loop (non-blocking) ----------
def receive_loop():
    global connected
    while connected:
        try:
            # Use select to check if data is available (non-blocking)
            ready = select.select([client], [], [], 0.1)
            if ready[0]:
                data = client.recv(4096)
                if not data:
                    connected = False
                    app.queue_message("ERROR", "Server disconnected")
                    break
                
                s = data.decode('utf-8', errors='ignore')
                print(f"[RECEIVED] {s}")  # Debug print

                # Handle control messages
                if s.startswith("__MESSAGE__:"):
                    _, rest = s.split(":", 1)
                    sender, text = rest.split(":", 1)
                    app.queue_message("MESSAGE", (sender, text))

                elif s.startswith("__USER_JOINED__:"):
                    user = s.split(":", 1)[1]
                    app.queue_message("USER_JOINED", user)

                elif s.startswith("__USER_LEFT__:"):
                    user = s.split(":", 1)[1]
                    app.queue_message("USER_LEFT", user)

                elif s.startswith("__USERLIST__:"):
                    users = s.split(":", 1)[1]
                    users_list = users.split(",") if users else []
                    app.queue_message("USERLIST", users_list)
                    
        except socket.error as e:
            # Non-blocking socket will throw these errors when no data available
            if e.errno not in [11, 10035]:  # EAGAIN/EWOULDBLOCK on Linux/Windows
                print(f"Socket error: {e}")
                connected = False
                app.queue_message("ERROR", "Connection lost")
                break
        except Exception as e:
            print(f"Receive error: {e}")
            connected = False
            app.queue_message("ERROR", "Connection error")
            break
        
        time.sleep(0.01)  # Small delay to prevent CPU spinning

# Start receive thread
recv_thread = threading.Thread(target=receive_loop, daemon=True)
recv_thread.start()

# Handle window close
def on_closing():
    global connected
    connected = False
    app.cleanup()
    try:
        client.send(f"__DISCONNECT__:{username}".encode('utf-8'))
    except:
        pass
    try:
        client.close()
    except:
        pass
    root.destroy()

root.protocol("WM_DELETE_WINDOW", on_closing)

# Start the Tkinter main loop
print("Starting GUI...")
try:
    root.mainloop()
except Exception as e:
    print(f"GUI error: {e}")
finally:
    on_closing()