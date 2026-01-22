class Game:
    WIN_SCORE = 3 # score to win the round

    def __init__(self, gid: int):
        self.id = gid
        self.ready = False
        self.round_saved = False

        
        self.connections = 0 # server tracks connections

        
        self.names = ["", ""] # usernames 

        
        self.moves = [None, None]
        self.p1Went = False
        self.p2Went = False
        self.round_over = False
        self.last_result = ""
        self.last_winner = None  

       
        self.scores = [0, 0]
        self.game_over = False # game state 
        self.winner_id = None

        
        self.bg_colors = [(230, 245, 255), (235, 255, 235)] # player background colours

        
        self.aborted = False
        self.abort_msg = "" # check for disconnections
        self.disconnected_player = None

        
        self.rematch_requests = set()# rematch

    def connected(self):
        return self.ready

    def set_name(self, player_id: int, username: str):
        self.names[player_id] = username

    def get_player_move(self, p: int):
        return self.moves[p]

    def play(self, player: int, move: str):
        if self.game_over or self.aborted:
            return

        self.moves[player] = move
        if player == 0:
            self.p1Went = True
        else:
            self.p2Went = True

        if self.p1Went and self.p2Went:
            self.resolve_round()

    def bothWent(self):
        return self.p1Went and self.p2Went # make sure both players have gone

    def resolve_round(self):
        if self.round_over or self.aborted: # check if the round has finished
            return        

        p1 = (self.moves[0] or "").upper()[:1]
        p2 = (self.moves[1] or "").upper()[:1]

        w = -1 # logic for determing score
        if p1 == p2:
            w = -1
        elif (p1 == "R" and p2 == "S") or (p1 == "S" and p2 == "P") or (p1 == "P" and p2 == "R"):
            w = 0
        else:
            w = 1

        self.last_winner = w

        if w == -1:
            self.last_result = "Draw!"
        else:
            loser = 1 - w
            self.scores[w] += 1
            self.scores[loser] -= 1
            self.last_result = f"{self.names[w] or ('P'+str(w))} wins the round!"
        
        if self.scores[0] >= self.WIN_SCORE or self.scores[1] >= self.WIN_SCORE:
            self.game_over = True
            self.winner_id = 0 if self.scores[0] >= self.WIN_SCORE else 1

        self.round_over = True # round is over

    def reset_round(self):
        self.moves = [None, None]
        self.p1Went = False
        self.p2Went = False
        self.round_over = False
        self.last_result = ""
        self.last_winner = None
        self.round_saved = False

    def request_rematch(self, username: str):
        
        if self.aborted:
            self.aborted = False# allow rematch after disconnect
            self.abort_msg = ""
            self.disconnected_player = None

        self.rematch_requests.add(username)

        if self.names[0] in self.rematch_requests and self.names[1] in self.rematch_requests:
            self.rematch_requests.clear()
            self.scores = [0, 0]
            self.game_over = False
            self.winner_id = None
            self.reset_round()

    def mark_disconnect(self, player_id: int):
        if self.aborted:
            return
        self.aborted = True
        self.disconnected_player = player_id
        leaver = self.names[player_id] or f"Player {player_id}"
        self.abort_msg = f"{leaver} disconnected. Match aborted." # let the player know an match has quit because of disconnect
