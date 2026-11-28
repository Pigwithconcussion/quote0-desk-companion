# Hachiware Desk Companion for Quote/0

[简体中文](README.md)

A Python desk companion for the Quote/0 e-ink display. Hachiware changes scenes with the workday, reminds you to drink water, stretch, and rest your eyes, and displays one-off or scheduled messages. Pillow renders 296 × 152 one-bit PNGs, SQLite stores messages and submission state, and the Dot. Image API sends frames to the device.

## E-ink gallery

| Everyday scenes | Reminders and notes |
| --- | --- |
| ![Hachiware waving hello](docs/screens/01_morning.png)<br>Good morning | ![Hachiware holding up a cup](docs/screens/04_water.png)<br>Water break |
| ![Hachiware holding a flower](docs/screens/03_idle.png)<br>Desk companion | ![Hachiware sitting down to lunch](docs/screens/07_lunch.png)<br>Lunch break |
| ![Hachiware resting at the desk](docs/screens/08_nap.png)<br>Afternoon nap | ![Hachiware holding an envelope](docs/screens/13_letter.png)<br>Example note |

[Browse all 14 monochrome 296 × 152 screens](docs/screens/)

## Features

- **Workday scenes** — Twelve scenes cover greetings, work, lunch, naps, and downtime. Work scenes rotate roughly every 30 minutes and reminders last 10 minutes by default.
- **Personal messages** — Two dedicated scenes support local previews, immediate or scheduled delivery, signatures, listing, and cancellation. A newly active message takes priority, and the current scene resumes when it ends.
- **Previews and demo** — Generate a local preview or the full 14-scene gallery. The on-device demo cycles through the 12 everyday scenes at 60-second intervals by default.
- **Rendering and delivery** — Chinese captions with optional Japanese scene labels, duplicate-frame suppression, and retries with backoff.

## Preview locally

Install Python 3.12 or later. On Linux or macOS, set `fallback_font` in `config.json` to an available Chinese font after installing the dependencies. If your system uses `python3`, substitute it for `python` in these commands.

```sh
git clone https://github.com/Pigwithconcussion/quote0-desk-companion.git
cd quote0-desk-companion
python -m pip install -r requirements.txt
```

Then run the local checks and previews from the repository root.

```sh
python -m pet doctor
python -m pet gallery
python -m pet send "Time for a break." --scene 13_letter
```

The gallery is saved to `output/gallery.png`, and the message preview is saved to `output/message_preview.png`. These commands run locally. Message previews only render an image.

## Connect Quote/0

1. Connect the device to Wi-Fi in the Dot. app, obtain its API key and serial number, and add an **Image API** loop item.
2. Set `DOT_API_KEY` and `DOT_DEVICE_ID` in the program's environment. Alternatively, use the local file specified by `credentials` in `config.json`. The default file is `设备密钥&信息.txt` and accepts two lines, `API KEY: …` and `设备序列号: …`. Keep real credentials and device-specific values on your own machine.
3. The program automatically selects a single Image API loop item. If several exist, set `task_key` in your local configuration to select the target. To dedicate the display to the companion, keep only the target loop item in the Dot. app and avoid overlapping fixed content.
4. Run `python -m pet doctor --live` to check device status and available image slots in read-only mode.

## Run the scheduler and send messages

```sh
python -m pet run --live
```

This command continuously updates the device. Keep the computer powered on, online, and running the process. Press Ctrl+C to stop. The process checks for changes about every 15 seconds, handles scheduled messages, and restores scenes when messages expire. On restart, it recalculates what to display for the current time and skips expired messages. It stores local state in `runtime/pet.sqlite3`.

To try the scenes on the device, run `python -m pet run --live --demo --interval 60`. The demo cycles through the scenes regardless of the work schedule until the process stops. Active messages still take priority. Run the normal `run --live` command after stopping the demo to resume the workday schedule.

```sh
python -m pet send "Nice work today!" --scene 14_miss_you --minutes 30 --live
python -m pet send "Remember to drink water." --at "2030-01-07T15:00" --until "2030-01-07T15:30" --live
python -m pet messages
python -m pet cancel 1 --live
```

With `--live`, sending and cancelling change the local queue and may submit an image to the device. Replace the example date with a future date, and use the message ID from `messages` when cancelling. Times without an offset are interpreted in Beijing time (UTC+8). Messages support up to 24 characters including punctuation, at most three rendered lines, and an optional `--signature` of up to eight characters.

A status of `submitted_not_read_receipt` confirms that the Dot. API accepted the submission. Display and readership require separate confirmation. A sleeping or offline device may update or clear a message later.

## Customize

| File or setting | What to change |
| --- | --- |
| `config.json` | Set workdays, start and end times, reminders, and fonts. The default is Monday through Friday, 09:00–18:00. In `date_overrides`, use `false` for a day off and `true` for a working day. |
| `copy.json` | Edit Chinese captions, which rotate by date. |
| `japanese.json` | Edit Japanese labels, or set `japanese_enabled` to `false` in the configuration. |
| `assets` setting | Point to the source image directory. To supply your own art, use the [scene names](pet/core.py) as filenames (for example, `01_morning.png`) and a 37:19 aspect ratio. Text overlays the right side. |
| [`assets/fonts`](assets/fonts/) | Bundled ZCOOL KuaiLe and Zen Maru Gothic Medium fonts and their OFL license files. |

## Tests and development status

```sh
python -m unittest discover -s tests -v
```

Tests use a mock API and in-memory SQLite. They cover schedule boundaries, rendering, message lifecycle, API payloads, and retries. Hardware integration checks confirmed successful API submissions and an updated device refresh timestamp. On-screen appearance, end-to-end message expiry, and long-running rotation still await on-device verification.

Planned work includes an automatic demo timeout, a temporary quiet mode, startup and crash recovery, holiday and make-up workday schedules, and editing existing scheduled messages.

## Artwork and API references

Hachiware is a character from Nagano's *Chiikawa*. [Official Chiikawa character guide](https://www.anime-chiikawa.jp/)

The Python controller lives in [`pet/`](pet/), and the 14 scene images are in [`hachiware_office_pet_eink/`](hachiware_office_pet_eink/).

Official Dot. references include the [Image API](https://dot.mindreset.tech/docs/service/open/image_api), [Device Status API](https://dot.mindreset.tech/docs/service/open/device_status_api), and [Loop Tasks API](https://dot.mindreset.tech/docs/service/open/list_device_tasks_api).
