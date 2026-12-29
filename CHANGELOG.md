# Change log

## 0.1.1 (2026-12-29)
- **First calls on a real phone**, in both directions, with keypad tones and hanging up from either side. The phone's modem add-on for ModemManager needed fixes first; they are in vegas-arch-linux.
- Fixed: a long error message made the window wider than the screen and pushed everything to the right.
- Error messages are short now; what the modem said word for word goes to the log.
- Message buttons only show when an app for text messages is installed. Before, they did nothing useful without one.
- The keypad beeps during a call too. The tones were already sent, but not heard on this side.
- US and Canadian numbers are easier to read when the phone is set to another region.

## 0.1.0 (2026-12-29)
- First version, made from the phone app of [vegas-arch-linux](https://github.com/TheRealMatthew4/vegas-arch-linux) and rebuilt on ModemManager so that it can run on other Linux phones.
- Tested with a simulated modem only, on Fedora and Alpine. No real call has been made with it yet.
