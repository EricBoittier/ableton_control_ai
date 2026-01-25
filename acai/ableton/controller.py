from acai.utils import LIVE_IP, LIVE_IN_PORT, PY_LISTEN_PORT
from pythonosc import udp_client
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import BlockingOSCUDPServer


class AbletonController:
    """Handles OSC communication with Ableton Live."""
    
    def __init__(self):
        self.track_names = []
        self.client = udp_client.SimpleUDPClient(LIVE_IP, LIVE_IN_PORT)
        self.connected = False
        
    def connect(self):
        """Attempt to connect and get track names from Ableton."""
        try:
            dispatcher = Dispatcher()
            dispatcher.map("/live/song/get/track_names", self._on_track_names)
            
            # Use a short timeout for connection check
            server = BlockingOSCUDPServer(("0.0.0.0", PY_LISTEN_PORT), dispatcher)
            server.socket.settimeout(2.0)
            
            self.client.send_message("/live/song/get/track_names", [])
            server.handle_request()
            server.server_close()
            
            self.connected = len(self.track_names) > 0
            return self.connected
        except Exception as e:
            print(f"Could not connect to Ableton: {e}")
            print("Running in demo mode (no Ableton connection)")
            self.connected = False
            return False
    
    def _on_track_names(self, addr, *args):
        self.track_names = list(args)
        print(f"Connected to Ableton - Tracks: {self.track_names}")
    
    def fire_scene(self, scene_row):
        """Fire all clips in the specified scene row."""
        if self.connected:
            for t in range(len(self.track_names)):
                self.client.send_message("/live/clip_slot/fire", [t, scene_row])
            print(f"🎵 Fired scene {scene_row}")
        else:
            print(f"🎵 [Demo] Would fire scene {scene_row}")

    # todo: add a method to get the tempo of the current project
    def set_tempo(self, tempo):
        """Set the tempo of the current project."""
        self.client.send_message("/live/tempo/set", [tempo])
    # todo: add a method to get the time signature of the current project
    def set_time_signature(self, time_signature):
        """Set the time signature of the current project."""
        self.client.send_message("/live/time_signature/set", [time_signature])