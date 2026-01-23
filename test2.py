import time

from pythonosc import udp_client
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import BlockingOSCUDPServer

LIVE_IP = "127.0.0.1"
LIVE_IN_PORT = 11000
PY_LISTEN_PORT = 11001

track_names = []


def on_track_names(addr, *args):
    global track_names
    track_names = list(args)
    print("Tracks:", track_names)


dispatcher = Dispatcher()
dispatcher.map("/live/song/get/track_names", on_track_names)
server = BlockingOSCUDPServer(("0.0.0.0", PY_LISTEN_PORT), dispatcher)
client = udp_client.SimpleUDPClient(LIVE_IP, LIVE_IN_PORT)

# ask Live for tracks
client.send_message("/live/song/get/track_names", [])

# process one reply
server.handle_request()


def do_dispatch(scene_row):
    for t in range(len(track_names)):
        client.send_message("/live/clip_slot/fire", [t, scene_row])
        print("Fired scene row", scene_row)


for scene_row in range(3):
    do_dispatch(scene_row)
    time.sleep(1)
