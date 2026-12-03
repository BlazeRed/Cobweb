# Cobweb

Cobweb is a GNOME app for Ubuntu. It lists every installed app with its source (apt, Snap, Flatpak, AppImage or a manual install), shows how much each app is used, and suggests what you can remove to keep your PC clean.

![Cobweb suggestions page](data/screenshots/suggestions.png)

## Install

Cobweb needs Ubuntu 24.04 or newer on a 64-bit Intel or AMD PC (x86_64).

1. Install Flatpak and add Flathub, which provides the GNOME runtime:

   ```sh
   sudo apt install flatpak
   flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
   ```

2. Download `Cobweb.flatpak` from the [latest release](https://github.com/BlazeRed/Cobweb/releases/latest).

3. In the download folder, install it:

   ```sh
   flatpak install --user Cobweb.flatpak
   ```

Start Cobweb from the app grid or with `flatpak run io.github.BlazeRed.Cobweb`. If you just installed Flatpak, log out and in again to see the icon.

There are no automatic updates. When it starts, Cobweb checks GitHub and tells you if a newer version exists (you can turn this off in Preferences). To update, download the new file and install it as above. To uninstall, run `flatpak uninstall io.github.BlazeRed.Cobweb`.

## Access to your system

**Cobweb has full access to your computer. The Flatpak sandbox does not protect you from it.** To list and remove apps it runs commands on your system, outside the sandbox.

- Cobweb removes something only after you confirm, and shows you the command first.
- apt removals ask for your password.
- Cobweb itself uses the network only to check GitHub for a new version, and to download gpk when you ask for it.

## gpk

Cobweb reads the installed packages with [gpk (glazepkg)](https://github.com/neur0map/glazepkg), made by neur0map and licensed under GPL-3.0. Cobweb runs it as a separate program. If you do not have gpk, Cobweb can download it from its releases page into its own data folder.

## Development

Requirements: `flatpak-builder` and the GNOME 51 SDK.

```sh
sudo apt install flatpak-builder
flatpak install flathub org.gnome.Sdk//51
```

Build, install and run:

```sh
flatpak-builder --user --install --force-clean build-dir io.github.BlazeRed.Cobweb.json
flatpak run io.github.BlazeRed.Cobweb
```

Run the unit tests with `python3 -m unittest`.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
