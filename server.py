import socket
import threading

HOST = "0.0.0.0"
PORT = 5000

clients = {}   # {socket: username}
usernames = set()  # Track all usernames for user list


# ---------------------------------------
# Broadcast message to all connected users
# ---------------------------------------
def broadcast(msg, exclude=None):
    disconnected_clients = []
    for client in list(clients.keys()):  # Use list to avoid modification during iteration
        if client != exclude:
            try:
                client.send(msg.encode())
            except:
                disconnected_clients.append(client)
    
    # Clean up disconnected clients
    for client in disconnected_clients:
        if client in clients:
            username = clients[client]
            print(f"[CLEANUP] Removing disconnected client: {username}")
            if client in clients:
                del clients[client]
            if username in usernames:
                usernames.remove(username)
            try:
                client.close()
            except:
                pass


# ---------------------------------------
# Send user list to all clients
# ---------------------------------------
def broadcast_user_list():
    user_list = ",".join(usernames)
    broadcast(f"__USERLIST__:{user_list}")


# ---------------------------------------
# Handle each client
# ---------------------------------------
def handle_client(sock):
    username = None
    try:
        # First message is username
        username = sock.recv(1024).decode().strip()
        
        # Check if username already exists
        if username in usernames:
            sock.send("__USERNAME_TAKEN__".encode())
            sock.close()
            return
        
        # Register new user
        clients[sock] = username
        usernames.add(username)
        
        sock.send("__LOGIN_SUCCESS__".encode())
        
        print(f"[JOINED] {username}")
        broadcast(f"__USER_JOINED__:{username}", exclude=sock)
        broadcast_user_list()

        # Main message loop
        while True:
            msg = sock.recv(1024).decode()
            if not msg:
                break

            if msg.startswith("__DISCONNECT__"):
                break

            if msg.startswith("__MESSAGE__"):
                # Forward the message as is to all clients
                broadcast(msg, exclude=sock)

    except Exception as e:
        print(f"[ERROR] Client handling error: {e}")

    # Cleanup
    if username:
        print(f"[LEFT] {username}")
        
        # Remove from tracking
        if sock in clients:
            del clients[sock]
        if username in usernames:
            usernames.remove(username)
        
        # Notify other clients
        broadcast(f"__USER_LEFT__:{username}", exclude=sock)
        broadcast_user_list()
    
    try:
        sock.close()
    except:
        pass


# ---------------------------------------
# Server Start
# ---------------------------------------
server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server.bind((HOST, PORT))
server.listen()

print(f"[SERVER STARTED] Listening on {HOST}:{PORT}")
print(f"[INFO] Server is compatible with the new GUI client")

try:
    while True:
        client_socket, addr = server.accept()
        print(f"[NEW CONNECTION] From {addr}")
        threading.Thread(target=handle_client, args=(client_socket,), daemon=True).start()
except KeyboardInterrupt:
    print("\n[SERVER SHUTDOWN]")
finally:
    server.close()