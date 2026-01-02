import logging
import subprocess
import os
from pathlib import Path

logger = logging.getLogger("stt.indicator")

class RecordingIndicator:
    """Recording indicator using a separate GTK script."""
    
    def __init__(self):
        self.process = None
        self.helper_path = Path(__file__).parent / "indicator_helper.py"
    
    def show(self):
        """Show recording indicator by launching the helper script."""
        if self.process is None:
            try:
                # Use system python to ensure GTK (gi) is available
                self.process = subprocess.Popen(
                    ["/usr/bin/python3", str(self.helper_path)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )
                logger.debug("Recording indicator process started")
            except Exception as e:
                logger.error(f"Failed to show recording indicator: {e}")
    
    def hide(self):
        """Hide recording indicator by killing the helper process."""
        if self.process:
            try:
                self.process.terminate()
                self.process.wait(timeout=1)
            except Exception as e:
                logger.warning(f"Error hiding indicator: {e}")
            finally:
                self.process = None
                logger.debug("Recording indicator process stopped")
