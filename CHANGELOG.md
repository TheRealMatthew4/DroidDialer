# Change log

## 0.1.2 (2026-12-29)
- **Flatpak** for phones and PCs, tried on a real phone: a call out, a call in while the app was closed, keypad tones, and switching between speaker and Bluetooth headphones. Earpiece and speaker could not be compared there. On desktops without the background portal it does not start by itself after a restart; the README has a workaround.
- **Updates:** a signed Flatpak source, so that new versions arrive with `flatpak update`. If you installed a file from the releases page before this was added, install it again once.
- Fixed: 0.1.1 still called itself 0.1.0 on the About page.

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
