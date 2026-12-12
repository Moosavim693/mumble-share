# Clients

## Stock Mumble clients (any version, any platform)

Voice works as usual. For screens, use the browser:

1. When someone starts sharing, your channel chat shows *"X started sharing their screen. Watch in your browser"*. Click it, or open `https://DOMAIN/watch/` yourself.
2. Type your Mumble name exactly as it shows in Mumble.
3. A 6-digit code appears in your Mumble chat. Type it in the page.
4. You're watching. Press **Start sharing** to share your own screen.

Watching works in current desktop and mobile browsers. Sharing needs a browser that can capture the screen (desktop Chrome, Edge or Firefox). Most mobile browsers can't.

## Custom client

A fork of Mumble 1.6 with **Share screen** and **Watch screens** buttons in the toolbar. Source: [Moosavim693/mumble](https://github.com/Moosavim693/mumble), branch `screenshare`.

It comes with **share-helper**, a small window built on Qt WebEngine (Chromium) that does the capture and playback. Mumble starts it in the background when you first click a button and talks to it over a local socket (`mumble-share-helper-<your user>`).

### Linux

Two packages, same contents:

| Package | How to run |
|---|---|
| `Mumble_Screen_Share-<version>-x86_64.AppImage` | `chmod +x` it and run it. Needs FUSE. |
| `mumble-share-<version>-linux-x86_64.tar.gz` | Extract, run `mumble-share/mumble-share`. No FUSE needed. `install-desktop-entry.sh` adds it to your app menu. |

- Needs glibc 2.39 or newer: Ubuntu 24.04+, Debian 13+, Fedora 40+, Mint 22+, Arch, openSUSE Tumbleweed.
- Everything else is bundled: Qt 6.9, Qt WebEngine built with PipeWire, protobuf and the rest.
- On Wayland, sharing goes through your desktop's screen-share portal and PipeWire. You need `xdg-desktop-portal` plus your desktop's backend (`-gnome`, `-kde`, `-hyprland`, `-wlr`). Most desktops install it already.
- On Ubuntu 23.10+, AppArmor blocks the Chromium sandbox for unpackaged apps. share-helper notices and turns its sandbox off.

Build it yourself in Docker (any distro, nothing installed on the host but Docker or Podman):

```bash
git clone --recursive -b screenshare https://github.com/Moosavim693/mumble.git
cd mumble && ./screenshare/docker/build.sh      # output in dist/
```

### Settings: separate from stock Mumble

The custom client runs as its own app, "MumbleShare":

| | Custom client | Stock Mumble |
|---|---|---|
| Settings | `~/.config/Mumble/MumbleShare/` | `~/.config/Mumble/Mumble/` |
| Database (favorites, etc.) | `~/.local/share/Mumble/MumbleShare/` | `~/.local/share/Mumble/Mumble/` |

On first launch it copies your stock Mumble settings (certificate, audio setup, shortcuts) and database (favorites), leaving out saved window layouts. This works on Linux and Windows, so installing over a stock Mumble keeps your identity on servers. On Windows the folders are under `%LOCALAPPDATA%` and `%APPDATA%` instead, with the same `Mumble\MumbleShare` names. After that the two never touch each other's files, and both can run at the same time.

### Windows

| Package | What it does |
|---|---|
| `mumble-share-<version>-windows-x64-setup.exe` | Installs to `C:\Program Files\Mumble\client` with share-helper next to `mumble.exe`. Installs the Visual C++ runtime if it's missing. |
| `mumble-share-<version>-windows-x64.zip` | Portable. Unzip anywhere and run `mumble-share\mumble.exe`. Keep the `share-helper` folder next to it. |

- The installer uses Mumble's own upgrade code. It replaces an installed Mumble 1.5 (or older) in place, and later versions of this installer update it the same way.
- A newer official Mumble installer would replace it again, and this installer won't downgrade an official Mumble 1.6 that's newer than it.
- Neither is code-signed yet, so SmartScreen warns on first start: **More info → Run anyway**.

### Using it

1. Connect to a server that runs mumble-share. The log says *"Screen sharing is available on this server"* and the two buttons turn on.
2. **Share screen**: pick a screen or window in the picker. Everyone in your channel can watch.
3. **Watch screens**: opens the viewer for your channel.
4. Changing channel while watching follows you to the new channel. Changing channel while sharing stops the share.

On servers without mumble-share, the buttons stay off with the tooltip *"This server doesn't support screen sharing"*.

### share-helper on its own

```
share-helper --test          built-in capture test page
share-helper --url <https>   open any https page (capture is allowed for that origin only)
share-helper --background    start hidden and wait for Mumble (how Mumble starts it)
```

`--test` is the quickest way to check whether screen capture works on a machine, separately from the server.
