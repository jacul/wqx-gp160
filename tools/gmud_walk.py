# Walk GMUD's character from wherever it stands to any room and tile, the way a player does: by
# tapping the map, and reading after each tap where the character got to. No jumps, no changed
# program: it works on the original GP160 version. The first step of an auto-play mode.
#
#   gmud_walk.py reach GMUD.raw                          is every room reachable on foot?
#   gmud_walk.py route GMUD.raw ROOM X Y ROOM X Y        the shortest walk between two tiles
#   gmud_walk.py newgame GMUD.bin OUT.state              a new character "abc" at home (0, 4, 4)
#   gmud_walk.py go GMUD.raw STATE ROOM X Y [OUT.state]  walk there in the probe
#   gmud_walk.py tour GMUD.raw STATE [N [SEED]]          walk to N random floor tiles in turn
#
# GMUD.raw is the program unpacked with gmud_data.py unpack; rooms are numbered as the game does
# (gmud_data.py rooms lists them). Needs build/gp160-probe and firmware/gp160.obj.
#
# The world (second bank of the program): floor and door tiles can be walked on, objects and NPCs
# can't (the step check at $5248: tile word & $1FFF below $0400 floor, $0400 object, $0800 door,
# $0C00 NPC). A door always puts you at its entry's room and tile ($5479).
#
# Where the character is, in memory: $2005 the room; $2034/$2036 the camera in tiles and
# $2038/$203A in pixels; $203F/$2041 the sprite on the map's screen. The sprite's top-left in the
# room is camera + sprite, and the tile under its feet is ((x + 20) / 32, (y + 36) / 32), as the
# step check works it out.
#
# Moving: a tap at screen (tx, ty) sends the sprite to camera + (tx - 16, ty - 32) on an 8-pixel
# grid, stopping at anything in the way; how long the pen is down doesn't matter. A tap on or near
# the sprite (x sx - 6 to sx + 38, y sy - 6 to sy + 56) opens the 查看/物品/技能/功能 menu
# instead, which then takes the taps. The up and down keys start a walk that doesn't stop, so
# they're no use for steps. The walker taps the end of each straight run of the route (a door ends
# one), waits until the sprite stops, and plans again from where it really is.
import os
import pty
import random
import select
import subprocess
import sys
import time
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gmud_data

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBE = [f'{ROOT}/build/gp160-probe', f'{ROOT}/firmware/gp160.obj']
DIRS = {'left': (-1, 0), 'right': (1, 0), 'up': (0, -1), 'down': (0, 1)}

# From a GP160 just switched on: install the package, open it, start a new game and make a
# character called abc, who starts at home.
NEWGAME = '''run 6
key confirm 0.6
run 8
key confirm 0.6
run 8
key cancel
run 2
install {package}
run 2
tap 15 6
run 2
key down
run 0.5
key confirm
run 2
key confirm
run 8
key confirm
run 3
key confirm
run 2
tap 23 118
run 1
tap 38 120
run 0.5
tap 110 137
run 0.5
tap 82 137
run 0.5
key confirm
run 2
key confirm
run 2
key confirm
run 3
save {out}
peek 2005 1
'''


class World:
    def __init__(self, raw):
        self.map = gmud_data.Map(open(raw, 'rb').read())
        self.rooms = {n: (name, w, h, tiles) for n, name, w, h, tiles in self.map.rooms()}

    def tile(self, room, x, y):
        name, w, h, tiles = self.rooms[room]
        if not (0 <= x < w and 0 <= y < h):
            return None
        return tiles[y * w + x] & 0x1FFF

    def kind(self, word):
        return (word >> 10) & 7 if word is not None else None

    def steps(self, room, x, y):
        """Where one step from (room, x, y) can lead: (direction, room, x, y)."""
        for d, (dx, dy) in DIRS.items():
            word = self.tile(room, x + dx, y + dy)
            k = self.kind(word)
            if k == 0:
                yield d, room, x + dx, y + dy
            elif k == 2:
                to_room, tx, ty = self.map.door(word & 0xFF)
                yield d, to_room, tx, ty

    def route(self, start, goal):
        """The fewest steps from start to goal: a list of (room, x, y, direction taken to get
        there), the first with direction None; or None when there is no way."""
        prev = {start: (None, None)}
        q = deque([start])
        while q:
            s = q.popleft()
            if s == goal:
                path = []
                while s:
                    before, d = prev[s]
                    path.append((*s, d))
                    s = before
                return path[::-1]
            for d, r, x, y in self.steps(*s):
                if (r, x, y) not in prev:
                    prev[r, x, y] = (s, d)
                    q.append((r, x, y))
        return None

    def floor(self):
        return [(r, x, y) for r, (name, w, h, tiles) in self.rooms.items()
                for y in range(h) for x in range(w) if self.kind(self.tile(r, x, y)) == 0]


class Probe:
    """build/gp160-probe, talked to a line at a time. Its output goes to a pty, so that each line
    comes back as soon as it's written."""

    def __init__(self):
        master, slave = pty.openpty()
        self.p = subprocess.Popen(PROBE, stdin=subprocess.PIPE, stdout=slave, stderr=slave, text=True)
        os.close(slave)
        self.out = master
        self.buf = b''

    def send(self, line):
        self.p.stdin.write(line + '\n')
        self.p.stdin.flush()

    def line(self, timeout=60):
        while b'\n' not in self.buf:
            r, _, _ = select.select([self.out], [], [], timeout)
            if not r:
                raise TimeoutError('the probe said nothing')
            self.buf += os.read(self.out, 4096)
        l, self.buf = self.buf.split(b'\n', 1)
        return l.decode('utf-8', 'replace').strip()

    def peek(self, addr, n):
        self.send('peek %x %d' % (addr, n))
        while True:
            l = self.line()
            if l.startswith('%04X:' % addr):
                return bytes.fromhex(l.split(':')[1])

    def close(self):
        self.p.stdin.close()
        self.p.wait()


class Walker:
    def __init__(self, probe, world):
        self.p, self.w = probe, world

    def where(self):
        """The room, the tile under the feet, the sprite in the room and the camera in pixels,
        and the sprite on the screen."""
        room = self.p.peek(0x2005, 1)[0]
        b = self.p.peek(0x2034, 16)
        cam = (b[0] * 32 + b[4], b[2] * 32 + b[6])
        sx, sy = b[11], b[13]
        x, y = cam[0] + sx, cam[1] + sy
        return room, ((x + 20) // 32, (y + 36) // 32), (x, y), cam, (sx, sy)

    def tap_to(self, tile):
        """Tap so the sprite heads for a tile: its feet in the middle of it."""
        room, _, (x, y), cam, (sx, sy) = self.where()
        tx, ty = tile[0] * 32 - 8 - cam[0] + 16, tile[1] * 32 - 24 - cam[1] + 32
        # a tap on or near the sprite opens the menu: push it out the way the sprite is to go
        if sx - 6 <= tx < sx + 38 and sy - 6 <= ty < sy + 56:
            if abs(tx - (sx + 16)) >= abs(ty - (sy + 32)):
                tx = sx + 40 if tx > sx + 16 else sx - 8
            else:
                ty = sy + 58 if ty > sy + 32 else sy - 8
        tx, ty = max(0, min(159, tx)), max(16, min(159, ty))
        self.p.send('tap %d %d 0.12' % (tx, ty))

    def settle(self):
        """Run until the sprite stops; return where it is."""
        last = None
        for _ in range(40):
            self.p.send('run 0.25')
            now = self.where()
            if now[:3] == last:
                return now
            last = now[:3]
        return now

    def go(self, goal_room, goal_tile, log=print):
        still, last = 0, None
        for _ in range(1000):
            room, tile, at, *_ = self.where()
            still = still + 1 if (room, at) == last else 0
            last = (room, at)
            if still >= 6:              # six taps that moved nothing: stuck
                log('stuck at %s %s' % (self.w.rooms[room][0], tile))
                return False
            if (room, tile) == (goal_room, goal_tile):
                return True
            path = self.w.route((room, *tile), (goal_room, *goal_tile))
            if not path:
                log('no way from %s to %s' % ((room, tile), (goal_room, goal_tile)))
                return False
            # the first straight run: steps in one direction within this room, and a door step at
            # its end taken as the tile the door is on
            d = path[1][3]
            dx, dy = DIRS[d]
            end_tile = tile
            for step in path[1:]:
                if step[3] != d:
                    break
                end_tile = (end_tile[0] + dx, end_tile[1] + dy)
                if step[0] != room:     # through a door: the run ends on the door tile
                    break
            self.tap_to(end_tile)
            now = self.settle()
            log('  %s %s -> tap %s -> %s %s' % (self.w.rooms[room][0], tile, end_tile,
                                               self.w.rooms[now[0]][0], now[1]))
        return False


def start(state):
    p = Probe()
    p.send('load ' + os.path.abspath(state))
    p.send('run 0.5')
    return p


def main(args):
    if len(args) >= 2 and args[0] == 'reach':
        w = World(args[1])
        seen = {(0, 4, 4)}
        q = deque(seen)
        while q:
            s = q.popleft()
            for _, r, x, y in w.steps(*s):
                if (r, x, y) not in seen:
                    seen.add((r, x, y))
                    q.append((r, x, y))
        rooms = {r for r, _, _ in seen}
        print('rooms reachable from home (0, 4, 4): %d of %d' % (len(rooms), len(w.rooms)))
        for n in sorted(set(w.rooms) - rooms):
            print('  not reachable: %d %s' % (n, w.rooms[n][0]))
    elif len(args) == 8 and args[0] == 'route':
        w = World(args[1])
        a, b = tuple(map(int, args[2:5])), tuple(map(int, args[5:8]))
        path = w.route(a, b)
        if not path:
            print('no way')
            return
        print('%d steps' % (len(path) - 1))
        for r, x, y, d in path:
            print('  %-6s %d %s (%d, %d)' % (d or '', r, w.rooms[r][0], x, y))
    elif len(args) == 3 and args[0] == 'newgame':
        out = subprocess.run(PROBE, input=NEWGAME.format(package=os.path.abspath(args[1]),
                             out=os.path.abspath(args[2])), capture_output=True, text=True).stdout
        room = [l for l in out.splitlines() if l.startswith('2005:')]
        print('saved %s, in room %s' % (args[2], room[-1].split(':')[1].strip() if room else '?'))
    elif len(args) in (6, 7) and args[0] == 'go':
        w = World(args[1])
        p = start(args[2])
        k = Walker(p, w)
        print('from', k.where()[:2])
        ok = k.go(int(args[3]), (int(args[4]), int(args[5])))
        print('arrived' if ok else 'gave up', k.where()[:2])
        if len(args) == 7:
            p.send('save ' + os.path.abspath(args[6]))
            p.peek(0x2005, 1)
        p.close()
    elif len(args) in (3, 4, 5) and args[0] == 'tour':
        w = World(args[1])
        n = int(args[3]) if len(args) > 3 else 8
        rng = random.Random(int(args[4]) if len(args) > 4 else 1)
        floor = w.floor()
        p = start(args[2])
        k = Walker(p, w)
        ok = 0
        for i in range(n):
            r, x, y = rng.choice(floor)
            here = k.where()[:2]
            route = w.route((here[0], *here[1]), (r, x, y))
            t0 = time.time()
            lines = []
            done = k.go(r, (x, y), log=lines.append)
            ok += done
            print('%d. %s %s -> %s %s: %s, %d steps, %d taps, %.0f s' % (
                i + 1, w.rooms[here[0]][0], here[1], w.rooms[r][0], (x, y),
                'arrived' if done else 'GAVE UP', len(route) - 1 if route else -1, len(lines),
                time.time() - t0))
            if not done:
                print('\n'.join(lines[-8:]))
        print('%d of %d' % (ok, n))
        p.close()
    else:
        sys.exit(open(__file__).read().split('\nimport')[0])


if __name__ == '__main__':
    main(sys.argv[1:])
