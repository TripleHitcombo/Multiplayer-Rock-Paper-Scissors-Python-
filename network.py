import socket
import pickle
import json

class Network:
    def __init__(self, server_host: str, port: int):
        self.server_host = server_host
        self.port = port
        self.addr = (self.server_host, self.port)

        self.client = socket.socket(socket.AF_INET, socket.SOCK_STREAM) # initalise the server
        self.client.connect(self.addr)

        self.p = None
        self.username = None

       
        msg = self._recv_json_line() # auth required sent as JSON
        if not msg or msg.get("type") != "auth_required":
            raise ConnectionError("Server did not send auth_required")

    def close(self):
        try:
            self.client.close() # close the socket and prevent crash if already closed
        except:
            pass

    def _send_json_line(self, obj: dict):
        msg = (json.dumps(obj) + "\n").encode("utf-8") # prevent TCP splitting 
        self.client.sendall(msg)

    def _recv_json_line(self):
        data = b""
        while b"\n" not in data:
            chunk = self.client.recv(4096) # another method for making sure there is no TCP packet splitting. return dict is passed and none if something goes wrong
            if not chunk:
                return None
            data += chunk
        line, _rest = data.split(b"\n", 1)
        if not line.strip():
            return None
        return json.loads(line.decode("utf-8"))

    def authenticate(self, mode: str, username: str, password: str) -> bool:
        self._send_json_line({"type": mode, "username": username, "password": password}) # authenticate based on password success

        res = self._recv_json_line()
        if not res:
            print("[AUTH] Server closed connection unexpectedly.") # any crashes or unexpected issues, close the server
            return False

        if not res.get("ok"):
            print("[AUTH]", res.get("msg"))
            return False

        pid_msg = self._recv_json_line()
        if not pid_msg or pid_msg.get("type") != "player_id": # if there are issues with player lockout or anything unexpected
            print("[AUTH] Server auth error")
            return False

        self.p = str(pid_msg.get("player"))
        self.username = username
        return True

    def getP(self):
        return self.p

    def send(self, data):
        self.client.sendall(str(data).encode("utf-8"))
        return pickle.loads(self.client.recv(4096 * 2))
