import unittest
from pathlib import Path


SOURCE = (Path(__file__).parents[1] / "extension" / "content.js").read_text(encoding="utf-8")


class ExtensionAdHandlingTests(unittest.TestCase):
    def test_detects_player_ad_state_and_visible_ad_controls(self):
        self.assertIn('player.classList.contains("ad-showing")', SOURCE)
        self.assertIn('player.classList.contains("ad-interrupting")', SOURCE)
        self.assertIn('.ytp-ad-player-overlay, .ytp-ad-text, .ytp-ad-skip-button-slot', SOURCE)
        self.assertIn('node.getClientRects().length > 0', SOURCE)

    def test_ad_state_blocks_all_three_progress_paths(self):
        update_sync = SOURCE.split("function updateSync", 1)[1].split("function resetTracking", 1)[0]
        sample_playback = SOURCE.split("function samplePlayback", 1)[1].split("async function flushProgress", 1)[0]
        ended_handler = SOURCE.split('document.addEventListener("ended"', 1)[1].split('window.addEventListener("pagehide"', 1)[0]
        self.assertIn("if (syncAdState()) return;", update_sync)
        self.assertIn("if (syncAdState()) return;", sample_playback)
        self.assertIn("if (syncAdState()) return;", ended_handler)

    def test_ad_entry_flushes_before_resetting_the_resume_baseline(self):
        ad_branch = SOURCE.split("if (adPlaying) {", 1)[1].split("} else {", 1)[0]
        self.assertLess(ad_branch.index("flushProgress();"), ad_branch.index("resetPlaybackBaseline();"))


if __name__ == "__main__":
    unittest.main()
