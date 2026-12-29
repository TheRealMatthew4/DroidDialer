# DroidDialer

A phone app for Linux phones: make and answer calls, with favorites, call history, contacts, blocked numbers and quick text replies. It talks to **ModemManager**, so it is not tied to one phone or one desktop.

> **Early version.** On one real phone (Moto G Power 2026, T-Mobile network, Arch Linux) calls in both directions work, with keypad tones and hanging up from either side. That phone's own software set up the call sound, so **call sound on other phones is untested**. The rest was tested against a simulated modem. **Do not rely on it for emergency calls**: keep another working phone or phone app. Reports from real phones are very welcome.

| | | | |
|---|---|---|---|
| ![Favorites](screenshots/favorites.png) | ![Recents](screenshots/recents.png) | ![Incoming call](screenshots/incoming.png) | ![In a call](screenshots/speaker.png) |

## What it does

- Calls: answer, decline, decline with a text message, mute, keypad tones, hold, second call, swap, merge
- One button for where the call is heard: earpiece, speaker, wired headphones
- Rings and vibrates through feedbackd where it is installed, so silent mode is respected; otherwise plays a ringtone
- Contacts of its own, import from vCard files, and the contacts of GNOME Contacts (read only)
- Blocks chosen numbers, hidden callers, or everybody who is not a contact. Blocking pauses for two days after an emergency call, so they can ring back
- Blacks out the app while the phone is held to an ear, if the phone has a proximity sensor
- Message buttons open your app for text messages, such as Chatty. Without one, they are hidden
- `tel:` links open the keypad with the number filled in. Nothing is dialled until you press the button

## Install

### As a Flatpak

On phones and PCs:

```
flatpak install --user https://therealmatthew4.github.io/DroidDialer/DroidDialer.flatpakref
```

Updates then come with `flatpak update` or your software app. The files on the [releases page](https://github.com/TheRealMatthew4/DroidDialer/releases) (`aarch64` for phones, `x86_64` for PCs) do the same.

Open DroidDialer once. After that it waits for calls in the background, also while its window is closed. ModemManager must be installed and running on the system.

**After a restart of the phone** it starts by itself only if the desktop offers this to Flatpaks. If `~/.config/autostart` has no DroidDialer file after the first start, make one:

```
mkdir -p ~/.config/autostart
cat > ~/.config/autostart/io.github.therealmatthew4.DroidDialer.desktop << END
[Desktop Entry]
Type=Application
Name=DroidDialer calls
Exec=flatpak run io.github.therealmatthew4.DroidDialer --service
END
```

The Flatpak has made and received a call on one real phone (Moto G Power 2026). Things to know:

- It may use the modem, the window, sound, notifications, vibration, the proximity sensor and the folder `Music/Ringtones`. It has no internet access.
- It asks PipeWire for the role of a sound manager. Without it, a Flatpak may not switch between earpiece and speaker.
- It cannot read the contacts of GNOME Contacts. Import them as a vCard file instead.
- If the phone falls asleep during a call, let it ask the system to stay awake: `flatpak override --user --system-talk-name=org.freedesktop.login1 io.github.therealmatthew4.DroidDialer`

`flatpak/build.sh` builds the files yourself; it only needs the `flatpak` program. `flatpak/publish.sh` puts a version into the signed source for updates (branch `gh-pages`).

### On the system

You need Python 3.9 or later, GTK 4.10 or later, PyGObject, ModemManager, and `pactl`.

| System | Packages |
|---|---|
| postmarketOS, Alpine | `apk add python3 py3-gobject3 gtk4.0 modemmanager pulseaudio-utils pipewire-tools make` |
| Debian, Mobian | `apt install python3-gi gir1.2-gtk-4.0 modemmanager pulseaudio-utils pipewire-bin make` |
| Arch, Danctnix | `pacman -S python-gobject gtk4 modemmanager libpulse pipewire make` |
| Fedora | `dnf install python3-gobject gtk4 ModemManager pulseaudio-utils pipewire-utils make` |

Only the Alpine installation has been tried.

```
sudo make install
```

Log out and in again: a small service then starts with the desktop and waits for calls. The app also starts it when needed. `sudo make uninstall` removes everything except your data in `~/.local/share/droiddialer`.

**Another phone app that is running, such as GNOME Calls, will ring as well.** Turn off its autostart if you want only this one.

## Call sound

The sound card has to be switched to its phone call setup during a call. WirePlumber 0.5.11 or later does this itself for sound cards with a "Voice Call" profile. On older systems callaudiod does it, and DroidDialer uses it if it is installed. If you hear nothing in a call, this is the first thing to check.

## Not there yet

- Bluetooth headsets in calls
- Emergency alerts (severe weather, AMBER alerts)
- Voicemail notices (you can save your voicemail number and call it)
- Calls on the lock screen, apart from the notification with its Answer and Decline buttons
- Choosing between two SIM cards
- Translations and a light theme

Text calls (typing instead of talking) are left out on purpose: every phone handles call sound differently.

## If something does not work

Stop the service and start it in a terminal, then try again:

```
pkill -f 'droiddialer --service'
droiddialer --service
```

Please add that output to your report, with the phone, the system and `mmcli -m any`. **Remove phone numbers, the IMEI and the SIM number first.**

## How it is built

`service.py` follows ModemManager's calls and serves the app over a private socket; `app.py` is what you see. `make check` runs the call tests against a simulated phone on private message buses, and `tests/screens.sh` takes the pictures above. `tests/flatpak.sh` tries a Flatpak file in the same way. None of them touches your real modem.

## Licence

MIT, except the icons in `droiddialer/icons`, which are Google's Material Symbols under the Apache License 2.0 (`LICENSE-icons`).
