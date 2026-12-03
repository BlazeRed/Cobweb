# Cobweb

Cobweb is a GNOME app for Ubuntu. It lists every installed app with its source (apt, Snap, Flatpak, AppImage or a manual install), shows how much each app is used, and suggests what you can remove to keep your PC clean.

> **Work in progress.** Not ready for use yet.

![Cobweb suggestions page](data/screenshots/suggestions.png)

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

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
