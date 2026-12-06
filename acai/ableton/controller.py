from acai.utils import LIVE_IP, LIVE_IN_PORT, PY_LISTEN_PORT
from pythonosc import udp_client
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import BlockingOSCUDPServer


class AbletonController:
    """Handles OSC communication with Ableton Live (via AbletonOSC)."""

    def __init__(self):
        self.track_names = []
        self.client = udp_client.SimpleUDPClient(LIVE_IP, LIVE_IN_PORT)
        self.connected = False

    def connect(self):
        """Check that AbletonOSC answers, then fetch the track names.

        A set with no tracks still counts as connected.
        """
        replies = {}

        def on_reply(addr, *args):
            replies[addr] = list(args)

        try:
            dispatcher = Dispatcher()
            dispatcher.map("/live/test", on_reply)
            dispatcher.map("/live/song/get/track_names", on_reply)

            server = BlockingOSCUDPServer(("127.0.0.1", PY_LISTEN_PORT), dispatcher)
            server.socket.settimeout(2.0)
            try:
                for addr in ("/live/test", "/live/song/get/track_names"):
                    self.client.send_message(addr, [])
                    server.handle_request()
            finally:
                server.server_close()
        except Exception as e:
            print(f"Could not connect to Ableton: {e}")

        self.connected = "/live/test" in replies
        self.track_names = replies.get("/live/song/get/track_names", [])
        if self.connected:
            print(f"Connected to Ableton - Tracks: {self.track_names}")
        else:
            print("Running in demo mode (no Ableton connection)")
        return self.connected

    def fire_scene(self, scene_index):
        """Launch a scene (with its tempo, signature and follow actions)."""
        if self.connected:
            self.client.send_message("/live/scene/fire", [int(scene_index)])
            print(f"🎵 Fired scene {scene_index}")
        else:
            print(f"🎵 [Demo] Would fire scene {scene_index}")

    def set_tempo(self, tempo):
        """Set the song tempo in BPM."""
        self.client.send_message("/live/song/set/tempo", [float(tempo)])

    def set_time_signature(self, numerator, denominator=4):
        """Set the song time signature, e.g. set_time_signature(3, 4)."""
        self.client.send_message("/live/song/set/signature_numerator", [int(numerator)])
        self.client.send_message("/live/song/set/signature_denominator", [int(denominator)])
