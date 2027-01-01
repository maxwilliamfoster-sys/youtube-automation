"""Every install of faster-whisper pins `av` too. It accepts any av from 11 up, but av 19 dropped an option it uses. On
1 Jan 2027 av 19.2.0 became the first 19 for Python 3.11: every speech check failed, so nothing could be posted."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Pins(unittest.TestCase):
    def test_av_is_pinned_wherever_faster_whisper_is_installed(self):
        files = [*ROOT.glob("requirements*.txt"), *(ROOT / ".github" / "workflows").glob("*.yml")]
        installs = re.compile(r"(?m)^(?!\s*#).*faster-whisper")
        using = [f for f in files if installs.search(f.read_text(encoding="utf-8"))]
        self.assertTrue(using)
        for f in using:
            self.assertRegex(f.read_text(encoding="utf-8"), r"(?m)(^|\s)av==\d", f.name)


if __name__ == "__main__":
    unittest.main()
