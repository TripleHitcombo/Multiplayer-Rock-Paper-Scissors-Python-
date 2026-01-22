import os
import json
import socket
import pickle # puts into binary and reconstructs on the client side
from _thread import start_new_thread

import bcrypt #for encrypting passwords. In the JSON file it is encrypted and even if the players have the same password, the string will be different
from game import Game


SERVER_HOST = "0.0.0.0"
PORT = 4040 
USERS_FILE = "users.json"


games = {}
idCount = 0
active_users = set()


def load_users_raw(): # these are the users that are added to the JSON file
    if not os.path.exists(USERS_FILE):
        with open(USERS_FILE, "w", encoding="utf-8") as f:
            json.dump({}, f, indent=2)

    with open(USERS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_users(users):
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(users, f, indent=2)

def normalize_users(raw):
   
    users = {}
    if not isinstance(raw, dict): 
        return users

    for name, val in raw.items(): # set parameter for the JSON file
        if isinstance(val, str):
            users[name] = {
                "pw": val,
                "wins": 0,
                "losses": 0,
                "points": 0,
                "fails": 0,
                "locked": False,
            }
        elif isinstance(val, dict):
            pw = val.get("pw") or val.get("pw_hash") or val.get("password") or ""
            users[name] = {
                "pw": pw,
                "wins": int(val.get("wins", 0)),
                "losses": int(val.get("losses", 0)),
                "points": int(val.get("points", 0)),
                "fails": int(val.get("fails", 0)),
                "locked": bool(val.get("locked", False)),
            }
        
    return users


def send_json_line(conn, obj: dict): # update JSON file
    msg = (json.dumps(obj) + "\n").encode("utf-8")
    conn.sendall(msg)

def recv_json_line(conn):
    data = b""
    while b"\n" not in data:
        chunk = conn.recv(4096)
        if not chunk:
            return None
        data += chunk

    line, _rest = data.split(b"\n", 1)
    if not line.strip():
        return None
    return json.loads(line.decode("utf-8"))


def handle_auth(conn): # if auth is right return the username
    
    global active_users

    send_json_line(conn, {"type": "auth_required"})

    req = recv_json_line(conn)
    if not req:
        return None

    t = (req.get("type") or "").strip().lower()
    username = (req.get("username") or "").strip() # check to type username and password
    password = (req.get("password") or "")

    if not username or not password:
        send_json_line(conn, {"type": "auth_result", "ok": False, "msg": "Missing username/password"}) # flag when password/username is wrong 
        return None

    raw = load_users_raw()
    users = normalize_users(raw)

    
    if t == "register": # register a new user and update JSON
        if username in users:
            send_json_line(conn, {"type": "auth_result", "ok": False, "msg": "Username already exists"})
            return None

        pw_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8") # all the details for a user in the JSON
        users[username] = {
            "pw": pw_hash,
            "wins": 0,
            "losses": 0,
            "points": 0,
            "fails": 0,
            "locked": False,
        }
        save_users(users)

        if username in active_users: # stop user logging into already logged in user
            send_json_line(conn, {"type": "auth_result", "ok": False, "msg": "User already logged in"})
            return None

        active_users.add(username) # add username to JSON
        send_json_line(conn, {"type": "auth_result", "ok": True, "msg": "Registered + logged in"})
        return username

    
    if t == "login": # another check to stop someone loggin in as another
        if username in active_users:
            send_json_line(conn, {"type": "auth_result", "ok": False, "msg": "User already logged in"})
            return None

        if username not in users: # check if incorrect username input
            send_json_line(conn, {"type": "auth_result", "ok": False, "msg": "Unknown user"})
            return None

        u = users[username] # message when account locked after too many unsuccessful attempts (Alter this to a time version later)
        if u.get("locked"):
            send_json_line(conn, {"type": "auth_result", "ok": False, "msg": "Account locked (too many attempts)"})
            return None

        stored_hash = (u.get("pw") or "").encode("utf-8") # check for a correct password and proceed
        ok = bcrypt.checkpw(password.encode("utf-8"), stored_hash)

        if not ok: # if the password is wrong add a fail counter
            u["fails"] = int(u.get("fails", 0)) + 1
            attempts_left = max(0, 3 - u["fails"])
            if u["fails"] >= 3:
                u["locked"] = True
                save_users(users)
                send_json_line(conn, {"type": "auth_result", "ok": False, "msg": "Account locked (3 failed attempts)"}) # after account lockout
            else:
                save_users(users)
                send_json_line(
                    conn,
                    {"type": "auth_result", "ok": False, "msg": f"Bad password ({attempts_left} attempts left)"}, # let them know how many failed attempts left
                )
            return None

        
        u["fails"] = 0 # when succeeded update fails before lockout to 0 again
        u["locked"] = False
        save_users(users)

        active_users.add(username) # let them know they logged in correctly
        send_json_line(conn, {"type": "auth_result", "ok": True, "msg": "Logged in"})
        return username

    send_json_line(conn, {"type": "auth_result", "ok": False, "msg": "Unknown auth type"}) 
    return None


def threaded_client(conn, player_id: int, game_id: int, username: str): # game parameter
    game_saved = False

    
    game = games.get(game_id)# tell game the username
    if game:
        game.set_name(player_id, username)

    while True:
        try:
            data = conn.recv(4096).decode("utf-8")
            if not data: # when a user disconnects
                
                break

            if game_id not in games:
                break

            game = games[game_id]
           
            if data == "get":
                pass

            elif data == "reset":
                
                if game.round_over and not game.game_over and not game.aborted: # only allow reset when game is over nor aborted
                    game.reset_round()

            elif data == "rematch": # allow the option to rematch
                game.request_rematch(username)
                

            elif data == "quit": # let the user quit
                break

            else:                
                game.play(player_id, data)

            
            if game.game_over and not game.round_saved: # only save a match result if the game is completed
                game.round_saved = True
                raw = load_users_raw()
                users = normalize_users(raw)

                w = game.winner_id # check for winner
                l = 1 - w
                w_name = game.names[w] or ""
                l_name = game.names[l] or ""

                if w_name in users: # win/loss points
                    users[w_name]["wins"] += 1
                    users[w_name]["points"] += 1
                if l_name in users:
                    users[l_name]["losses"] += 1
                    users[l_name]["points"] -= 1

                save_users(users)
                

            conn.sendall(pickle.dumps(game))

        except Exception as e:
            print("[SERVER] Client error:", e)
            break

    
    try:
        if game_id in games:
            g = games[game_id]
            g.mark_disconnect(player_id)  # quit the match for user if another quits mid-game
            g.connections = max(0, g.connections - 1)
            if g.connections == 0:
                del games[game_id]
    except:
        pass

    try:
        active_users.discard(username)
    except:
        pass

    try:
        conn.close()
    except:
        pass


def main():
    global idCount, games

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    s.bind((SERVER_HOST, PORT))
    s.listen(2)
    print(f"[SERVER] Listening on {SERVER_HOST}:{PORT}")

    while True:
        try:
            conn, addr = s.accept()
            print("[SERVER] Connected", addr) # ensure connected to server

            username = handle_auth(conn)
            if not username:
                print("[SERVER] Auth failed from", addr) # check if there are any server connection issues
                try:
                    conn.close()
                except:
                    pass
                continue

            
            idCount += 1 # start game and add players
            game_id = (idCount - 1) // 2

            if idCount % 2 == 1: # need at least 1 player to create a game
                games[game_id] = Game(game_id)
                games[game_id].connections = 1
                player_id = 0
                print("[SERVER] Creating game", game_id)
            else:
                games[game_id].ready = True # when another player joins, start the game
                games[game_id].connections += 1
                player_id = 1
                print("[SERVER] Game ready", game_id)

            
            send_json_line(conn, {"type": "player_id", "player": player_id})

            start_new_thread(threaded_client, (conn, player_id, game_id, username))

        except Exception as e:
            print("[SERVER] Main loop error:", repr(e))

if __name__ == "__main__":
    main()
