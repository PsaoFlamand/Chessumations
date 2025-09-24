import RPi.GPIO as GPIO
import time
import sys

import threading
play_online = False
new_game = False
resume_game = 'gmGQR1Sqkz1M'

class ChessSensorSystem:
    def __init__(self, move_detector, chess_board, lichess):
        self.selector_gpio_pins, self.signal_gpio_pin, self.mux_gpio_pins = self.setup_gpio()
        self.rotate = 0
        self.flip_board = 1
        self.previous_state = self.init_board()
        self.last_valid_board = [row[:] for row in self.previous_state]
        self.detector = move_detector
        self.board = chess_board
        self.initialize = True
        self.state_change = False
        self.count = 0
        self.print_refresh_rate = 10
        self.lichess = lichess
        
    def run(self):
        move = None
        check_board = True
        # self.lichess.print_account_info()
        
        if play_online and new_game:
            self.lichess.seek_game()           # Waits for a game match
        if play_online:
            threading.Thread(target=self.lichess.stream_game, daemon=True).start()
        
        try:
            while True:
                sensor_board = self.read_sensor_board()
                current_state = sensor_board
                self.count+= 1
                # print('self.board.board',self.board.board)
                # print('current_state',current_state)
                invalid_board = True
                while (self.state_change or self.initialize) and invalid_board:
                    self.count+= 1
                    sensor_board = self.read_sensor_board()
                    current_state = sensor_board
                    invalid_board = False
            
                    for x in range(8):
                        for y in range(8):
                            if (sensor_board[y][x] and self.board.board[y][x] == ' ') or (not sensor_board[y][x] and self.board.board[y][x] != ' '):
                                sensor_board[y][x] = None
                                invalid_board = True
                    
                    if self.count % self.print_refresh_rate == 0:
                        
                        self.print_sensor_board(sensor_board, move)
                    if invalid_board:
                        continue
                    invalid_board = False
                    
                    time.sleep(0.01)

                self.initialize = False
                self.state_change = False
                if self.count % self.print_refresh_rate == 0:
                    
                    self.print_sensor_board(sensor_board, move)
                if current_state != self.previous_state:
                    move, self.last_valid_board, self.state_change = self.detector.detect_move(self.previous_state, current_state, self.board, self.last_valid_board, self.flip_board)
                    print('move', move)
                    if play_online:
                        if self.last_valid_board == current_state and self.state_change and move != self.lichess.op_move:
                            self.lichess.send_move(move)
                    print('state_change', self.state_change)
                    if self.count % self.print_refresh_rate == 0:
                        
                        self.print_sensor_board(sensor_board, move)
                if play_online:
                    if self.count % self.print_refresh_rate == 0:
                        print('self.lichess.op_move',self.lichess.op_move)
                self.previous_state = current_state
                time.sleep(0.01)

        except KeyboardInterrupt:
            print("\nExiting...")

        finally:
            GPIO.cleanup()


    def init_board(self):
        return [
            [1,1,1,1,1,1,1,1],
            [1,1,1,1,1,1,1,1],
            [0,0,0,0,0,0,0,0],
            [0,0,0,0,0,0,0,0],
            [0,0,0,0,0,0,0,0],
            [0,0,0,0,0,0,0,0],
            [1,1,1,1,1,1,1,1],
            [1,1,1,1,1,1,1,1],
        ]

    def setup_gpio(self):
        GPIO.setmode(GPIO.BOARD)

        selector_gpio_pins = [8, 10, 12, 16]
        signal_gpio_pin = 18
        mux_gpio_pins = [22, 24, 26, 32]

        for pin in selector_gpio_pins + mux_gpio_pins:
            GPIO.setup(pin, GPIO.OUT)
            GPIO.output(pin, GPIO.LOW if pin in selector_gpio_pins else GPIO.HIGH)

        GPIO.setup(signal_gpio_pin, GPIO.IN)
        return selector_gpio_pins, signal_gpio_pin, mux_gpio_pins

    def read_sensor_board(self):
        sensor_readings = [0] * 64
        sensor_index = 0

        for mux in self.mux_gpio_pins:
            GPIO.output(mux, GPIO.LOW)
            for i in range(16):
                bits = f'{i:04b}'
                for j, bit in enumerate(bits[::-1]):
                    GPIO.output(self.selector_gpio_pins[j], GPIO.HIGH if bit == '1' else GPIO.LOW)
                time.sleep(0.001)
                sensor_readings[sensor_index] = 1 - GPIO.input(self.signal_gpio_pin)
                sensor_index += 1
            GPIO.output(mux, GPIO.HIGH)

        sensor_board = []
        row = []
        for index, reading in enumerate(sensor_readings):
            row.append(reading)
            if (index + 1) % 8 == 0:
                sensor_board.append(row[::-1] if (index // 8) % 2 == 0 else row)
                row = []

        for _ in range(self.rotate):
            sensor_board = self.rotate_board(sensor_board)
        if self.flip_board:
            sensor_board = sensor_board[::-1]
        return sensor_board

    def rotate_board(self, board):
        n = len(board)
        board = [list(row) for row in zip(*board)]
        for row in board:
            row.reverse()
        return board

    def print_sensor_board(self, sensor_board, move):
        sys.stdout.write("\033[H\033[J")
        # sys.stdout.write("\033[F" * 14)

        # self.board.print(sensor_board)
        print('---')
        for row in sensor_board:
            print(row)
        print('---')

        


class MoveDetector:
    def __init__(self, starting_board=None):
        self.from_square = None
        self.to_square = None
        self.previous_full_board = starting_board  # full piece layout if available

    def index_to_chess_notation(self, row, col, flip_board=False):
        file = chr(ord('a') + col)
        rank = str(row + 1) if flip_board else str(8 - row)
        return file + rank


    def detect_move(self, prev_board, current_board, board,last_valid_board, flip_board):
        move = None
        valid_move = False
        if current_board == last_valid_board:
            self.from_square = None
            self.to_square = None
        if self.to_square == self.from_square:
            self.from_square = None
            self.to_square = None
            # return None, last_valid_board, False
        if self.to_square and not self.from_square:
            self.from_square = None
            self.to_square = None            
        for row in range(8):
            for col in range(8):
                prev = prev_board[row][col]
                curr = current_board[row][col]

                if not self.from_square and (prev == 1 and curr == 0):
                    self.from_square = self.index_to_chess_notation(row, col, flip_board)

                elif prev == 0 and curr == 1:
                    self.to_square = self.index_to_chess_notation(row, col, flip_board)

        print('self.from_square',self.from_square)
        print('self.to_square',self.to_square)


        if self.from_square and self.to_square:
            move = f"{self.from_square}{self.to_square}"   # normal move
            valid_move = board.move(move[:2],move[2:])
            self.from_square = None
            self.to_square = None            
            if valid_move:
                return move, current_board, True
            else:
                '''Full state change detected, but the move was invalid'''
                return None, last_valid_board, True
            
            # Reset state after move is made

            

        return None, last_valid_board, False

class ChessBoard:
    def __init__(self):
        self.board = self.create_board()
        self.white_king_moved = False
        self.black_king_moved = False
        self.white_rooks_moved = [False, False]  # [left_rook, right_rook]
        self.black_rooks_moved = [False, False]
        self.white_en_passant_target = list()  # Track pawns for en passant
        self.black_en_passant_target = list()  # Track pawns for en passant
        self.castling = False
        self.move_history = []
        self.white_turn = True  # White goes first

    def create_board(self):
        board = [[" " for _ in range(8)] for _ in range(8)]

        '''Black pieces are upper case'''        
        board[7] = ["R", "N", "B", "Q", "K", "B", "N", "R"]
        board[6] = ["P" for _ in range(8)]
        
        '''White pieces are lower case'''        
        board[1] = ["p" for _ in range(8)]        
        board[0] = ["r", "n", "b", "q", "k", "b", "n", "r"]
        
        return board

    def print(self, sensor_board):
        
        print("   a b c d e f g h")
        print(" +-----------------+")
        for y in range(7,-1,-1):
            print(f"{y + 1}|", end=" ")
##            print(f"{y}|", end=" ")
            
            for x in range(8):
                if sensor_board[y][x] != None:
                    print(self.board[y][x], end=" ")
                else:
                    print('!', end=" ")
            print(f"|{y + 1}")
##            print(f"|{y}")
            
        print(" +-----------------+")
        print("   a b c d e f g h")
        

    def move(self, start, end):
        # Reset en passant target after any move
        if self.white_turn and self.white_en_passant_target:
            self.white_en_passant_target = list()
        if not self.white_turn and self.black_en_passant_target:
            self.black_en_passant_target = list()

            
        '''Starting coordinates'''
        start_row, start_col = int(start[1]) - 1, ord(start[0]) - ord('a')
        
        '''End coordinates'''
        end_row, end_col = int(end[1]) - 1, ord(end[0]) - ord('a')

        '''Check which piece is being moved'''
        piece = self.board[start_row][start_col]

        '''Check if the pieces being moves exists'''
        if piece == " ":
            print(f"Invalid move! There's no piece at {start}.")
            return False
        
        '''Check that the piece being moved belongs to the colour's turn'''
        if self.white_turn and piece.isupper() or not self.white_turn and piece.islower():
            print(f"It is {'white' if self.white_turn else 'black'}'s turn.")
            return False

        '''Check if the requested move is valid according to the rules of chess'''
        if not self.is_valid_move(piece, start_row, start_col, end_row, end_col):
            print(f"Illegal move for {piece} from {start} to {end}.")
            return False
        
        '''If King has moved, disable all future castling'''
        if piece.lower() == "k":
            if piece == "k":
                self.white_king_moved = True
            else:
                self.black_king_moved = True
                
        '''If Rook has moved, disable all future castling on that side of the board'''
        if piece.lower() == "r":
            if start_row == 0 and start_col == 0:
                self.white_rooks_moved[0] = True
            elif start_row == 0 and start_col == 7:
                self.white_rooks_moved[1] = True
            elif start_row == 7 and start_col == 0:
                self.black_rooks_moved[0] = True
            elif start_row == 7 and start_col == 7:
                self.black_rooks_moved[1] = True

        # Regular piece move
        self.board[end_row][end_col] = piece
        self.board[start_row][start_col] = " "
        
        if self.castling:
            if self.white_turn:
                if start_col >= end_col:
                    self.board[0][0] = ' '
                    self.board[0][3] = 'r'        
                else:
                    self.board[0][7] = ' '
                    self.board[0][5] = 'r'                      
            else:
                if start_col >= end_col:
                    self.board[7][0] = ' '
                    self.board[7][3] = 'R'        
                else:
                    self.board[7][7] = ' '
                    self.board[7][5] = 'R'    
            self.castling = False
        # Switch turn after the move
        self.move_history.append((start, end, piece))
        self.switch_turn()

        return True

    def switch_turn(self):
        self.white_turn = not self.white_turn

    def is_valid_move(self, piece, start_row, start_col, end_row, end_col):
        if piece.lower() == "p":  # Pawn
            return self.is_valid_pawn_move(piece, start_row, start_col, end_row, end_col)
        elif piece.lower() == "r":  # Rook
            return self.is_valid_rook_move(start_row, start_col, end_row, end_col)
        elif piece.lower() == "n":  # Knight
            return self.is_valid_knight_move(start_row, start_col, end_row, end_col)
        elif piece.lower() == "b":  # Bishop
            return self.is_valid_bishop_move(start_row, start_col, end_row, end_col)
        elif piece.lower() == "q":  # Queen
            return self.is_valid_queen_move(start_row, start_col, end_row, end_col)
        elif piece.lower() == "k":  # King
            return self.is_valid_king_move(piece, start_row, start_col, end_row, end_col)
        return False

    def is_valid_pawn_move(self, piece, start_row, start_col, end_row, end_col):
        direction = 1 if piece.islower() else -1  # Black moves down, White moves up
        # Regular pawn move (one square forward)
        if start_col == end_col and self.board[end_row][end_col] == " ":
            # If the pawn moves one square forward
            if end_row == start_row + direction:
                return True
            
            # Pawn initial two-square move (only allowed on the first move)
            if (piece == "p" and start_row == 1) or (piece == "P" and start_row == 6):

                if piece == 'p':
                    self.white_en_passant_target = [end_row, end_col]
                else:
                    self.black_en_passant_target = [end_row, end_col]

                ''' check that the pawn is trying to move two squares, and that the end square is free.'''
                '''Note that the first square is already checked to be free in the upper condition'''
                if end_row == start_row + 2 * direction and self.board[start_row + direction][start_col] == " ":
                    return True

        # Pawn capture move (diagonal move)
        if abs(start_col - end_col) == 1 and self.board[end_row][end_col] != " ":
            # The pawn moves one square diagonally to capture an opponent's piece
            if end_row == start_row + direction:
                return True

        # En passant logic
        if self.white_turn:
            en_passant_target = self.black_en_passant_target
        else:
            en_passant_target = self.white_en_passant_target
        if abs(start_col - end_col) == 1 and self.board[end_row][end_col] == " ":
            if (piece == "p" and start_row == 4) or (piece == "P" and start_row == 3):
                '''Check if en passant capture is possible'''
                if [end_row - direction, end_col] == en_passant_target:
                    self.board[en_passant_target[0]][en_passant_target[1]] = ' '
                    return True

        return False


    def is_valid_rook_move(self, start_row, start_col, end_row, end_col):
        if start_row != end_row and start_col != end_col:
            return False  # Rook must move in straight lines
        # Check for obstacles
        if start_row == end_row:
            for col in range(min(start_col, end_col) + 1, max(start_col, end_col)):
                if self.board[start_row][col] != " ":
                    return False
        elif start_col == end_col:
            for row in range(min(start_row, end_row) + 1, max(start_row, end_row)):
                if self.board[row][start_col] != " ":
                    return False
        return True

    def is_valid_knight_move(self, start_row, start_col, end_row, end_col):
        # Knights move in an "L" shape: two squares in one direction and one in another
        row_diff = abs(start_row - end_row)
        col_diff = abs(start_col - end_col)
        return (row_diff == 2 and col_diff == 1) or (row_diff == 1 and col_diff == 2)

    def is_valid_bishop_move(self, start_row, start_col, end_row, end_col):
        if abs(start_row - end_row) != abs(start_col - end_col):
            return False  # Bishops must move diagonally
        # Check for obstacles along the diagonal
        row_step = 1 if end_row > start_row else -1
        col_step = 1 if end_col > start_col else -1
        row, col = start_row + row_step, start_col + col_step
        while row != end_row and col != end_col:
            if self.board[row][col] != " ":
                return False
            row += row_step
            col += col_step
        return True

    def is_valid_queen_move(self, start_row, start_col, end_row, end_col):
        return self.is_valid_rook_move(start_row, start_col, end_row, end_col) or \
               self.is_valid_bishop_move(start_row, start_col, end_row, end_col)

    def is_valid_king_move(self, piece, start_row, start_col, end_row, end_col):
        # King can move one square in any direction
        row_diff = abs(start_row - end_row)
        col_diff = abs(start_col - end_col)
        
        # Castling check
        if abs(start_col - end_col) == 2 and row_diff == 0 and not self.king_has_moved(piece):
            
            return self.is_valid_castling(piece, start_row, start_col, end_row, end_col)
        
        return row_diff <= 1 and col_diff <= 1

    def king_has_moved(self, piece):
        return self.white_king_moved if piece.islower() else self.black_king_moved

    def is_valid_castling(self, piece, start_row, start_col, end_row, end_col):

        if piece.islower():  # White king
            if self.white_king_moved:
                return False
            if start_col >= end_col:
                if self.white_rooks_moved[0]:
                    return False
            else:
                if self.white_rooks_moved[1]:
                    return False

        else:  # Black king
            if self.black_king_moved:
                if start_col >= end_col:
                    if self.black_rooks_moved[0]:
                        return False
                else:
                    if self.black_rooks_moved[1]:
                        return False        

        # Ensure no pieces between king and rook
        if start_row == end_row:
            step = 1 if end_col > start_col else -1
            for col in range(start_col + step, end_col, step):
                if self.board[start_row][col] != " ":
                    return False
        self.castling = True                
        return True

    def is_check(self, player_color):
        king_position = self.find_king(player_color)
        return self.is_under_attack(king_position, player_color)

    def is_under_attack(self, position, player_color):
        # Check if any piece of the opposing color can attack the given position
        opponent_color = "white" if player_color == "black" else "black"
        for row in range(8):
            for col in range(8):
                piece = self.board[row][col]
                if piece != " " and (piece.isupper() and opponent_color == "white") or (piece.islower() and opponent_color == "black"):
                    if self.is_valid_move(piece, row, col, position[0], position[1]):
                        return True
        return False

    def find_king(self, player_color):
        # Find the king's position for the given player color
        for row in range(8):
            for col in range(8):
                piece = self.board[row][col]
                if (piece == 'K' and player_color == 'white') or (piece == 'k' and player_color == 'black'):
                    return (row, col)
        return None

import sys

class TeeLogger:
    def __init__(self, logfile_path):
        self.terminal = sys.stdout
        self.log = open(logfile_path, "a")

    def write(self, message):
        self.terminal.write(message)
        self.log.write(message)

    def flush(self):
        self.terminal.flush()
        self.log.flush()



class LichessGameManager:
    def __init__(self, api_token, time=5, increment=5):
        self.session = berserk.TokenSession(api_token)
        self.client = berserk.Client(session=self.session)
        self.time = time
        self.increment = increment
        self.game_id = resume_game
        self.played_moves = {}
        self.op_move = None

    # def print_account_info(self):
        # account = self.client.account.get()
        # print(f"[Lichess] Logged in as: {account['username']}")

    def seek_game(self):
        print(f"[Lichess] Seeking game: {self.time}+{self.increment}")
        self.client.board.seek(time=self.time, increment=self.increment, color='white')

        for event in self.client.board.stream_incoming_events():
            if event['type'] == 'gameStart':
                self.game_id = event['game']['id']
                print(f"[Lichess] Matched! Game ID: {self.game_id}")
                break

    def stream_game(self):
        if not self.game_id:
            raise Exception("No game_id. Run seek_game() or set game_id manually.")

        print(f"[Lichess] Starting move stream for game: {self.game_id}")

        for event in self.client.board.stream_game_state(self.game_id):
            self._handle_event(event)
        
    def _handle_event(self, event):
        if 'state' in event:
            self._process_moves(event['state'].get('moves', ''))
        elif event:
            self._process_moves(event.get('moves', ''))
            # self._print_clock(event)
        
    def _process_moves(self, moves_str):
        moves = moves_str.split()
        print('moves[-1]',moves[-1])
        self.op_move = moves[-1]
        
        # for index, move in enumerate(moves):
            # if index in self.played_moves:
                # continue

            # self.played_moves[index] = move
            # from_sq = move[:2]
            # to_sq = move[2:]
            # op_move = '{}{}'.format(from_sq, to_sq)
            # print(f"[Lichess] Move {index + 1}: {from_sq} → {to_sq}")

    # def _print_clock(self, event):
        # if 'wtime' in event and 'btime' in event:
            # white = int(event['wtime']) / 1000
            # black = int(event['btime']) / 1000
            # print(f"[Clock] White: {white:.1f}s | Black: {black:.1f}s")
            
    def send_move(self, move_uci):
        """
        Send a move (in UCI format, e.g., "e2e4") to Lichess.
        """
        if not self.game_id:
            raise Exception("No game ID set. Cannot send move.")

        print(f"[You] Sending move to Lichess: {move_uci}")
        try:
            self.client.board.make_move(self.game_id, move_uci)
        except Exception as e:
            print(f"[Error] Failed to send move")
            pass

            
if __name__ == "__main__":
    import berserk
    from datetime import datetime
    token = ''
    API_TOKEN = ""

    
    sys.stdout = TeeLogger("log.txt")
    sys.stderr = sys.stdout  # optional: pipe errors too
    
    detector = MoveDetector()
    lichess = LichessGameManager(API_TOKEN)
    
    board = ChessBoard()  # your existing display logic
    system = ChessSensorSystem(detector, board, lichess)
    system.run()


