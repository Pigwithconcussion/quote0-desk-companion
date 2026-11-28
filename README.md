# 小八陪你上班 · Quote/0 桌面陪伴

[English](README.en.md)

这是一个用 Python 驱动的 Quote/0 墨水屏桌面陪伴项目。小八会随工作日作息切换画面，提醒喝水、伸展和远眺，也可以展示即时或预约留言。Pillow 生成 296×152 的 1 位黑白 PNG，SQLite 保存留言与推送状态，Dot. 图片 API 将画面提交到设备。

## 墨水屏画廊

| 日常场景 | 提醒与留言 |
| --- | --- |
| ![小八挥手打招呼](docs/screens/01_morning.png)<br>早上好 | ![小八举起水杯](docs/screens/04_water.png)<br>喝水提醒 |
| ![小八捧着一朵花](docs/screens/03_idle.png)<br>桌边陪伴 | ![小八坐在午饭前](docs/screens/07_lunch.png)<br>午饭时间 |
| ![小八趴着午睡](docs/screens/08_nap.png)<br>午休时间 | ![小八拿着一封信](docs/screens/13_letter.png)<br>留言示例 |

[浏览全部 14 张 296×152 黑白画面](docs/screens/)

## 功能

- **日常陪伴**有 12 个场景，覆盖迎接、工作、午饭、午休、下班和休息日。工作画面约每 30 分钟切换，提醒默认展示 10 分钟。
- **留言**有两个专用场景，支持本地预览、即时发送、定时发送、署名、查看和撤下。新留言优先显示，结束后恢复当前场景。
- **本地预览**可生成单张图片和 14 个场景的总览。设备演示模式以 60 秒为默认间隔轮播 12 个日常场景。
- **图片显示**支持中文正文和可关闭的日语场景短句。相同画面去重，API 提交失败后按退避间隔重试。

## 本地预览

安装 Python 3.12 或更新版本。Linux 或 macOS 上，请在安装依赖后先将 `config.json` 中的 `fallback_font` 指向系统中可用的中文字体。系统的 Python 命令为 `python3` 时，请替换以下命令中的 `python`。

```sh
git clone https://github.com/Pigwithconcussion/quote0-desk-companion.git
cd quote0-desk-companion
python -m pip install -r requirements.txt
```

接下来在仓库根目录运行本地检查和预览。

```sh
python -m pet doctor
python -m pet gallery
python -m pet send "休息一下，喝口水。" --scene 13_letter
```

总览写入 `output/gallery.png`，留言预览写入 `output/message_preview.png`。这些命令在本地完成，预览留言也只生成图片。

## 连接 Quote/0

1. 在 Dot. App 中为设备配网，获取 API Key 与设备序列号，并添加一个**图片 API** 循环项。
2. 在运行程序的环境中设置 `DOT_API_KEY` 和 `DOT_DEVICE_ID`。也可以在 `config.json` 的 `credentials` 指定本地文件，默认文件名为 `设备密钥&信息.txt`，包含 `API KEY: …` 和 `设备序列号: …` 两行。凭据和实际设备的配置值仅保存在本机。
3. 只有一个图片 API 循环项时，程序会自动选择。使用多个图片 API 循环项时，在本机配置的 `task_key` 指定目标项。专属陪伴模式建议在 App 中仅保留目标循环项，并错开其他固定内容的时间窗。
4. 使用 `python -m pet doctor --live` 只读检查设备状态和图片槽位。

## 调度和留言

```sh
python -m pet run --live
```

这个命令持续向设备更新画面。请保持电脑开机、联网且进程运行，用 Ctrl+C 停止。进程约每 15 秒检查一次，预约生效和到期恢复依赖此进程。重新启动会按当前时间恢复，过期的待发留言会跳过。预约和提交状态存放在本机的 `runtime/pet.sqlite3`。

想在设备上快速体验日常画面时，可运行 `python -m pet run --live --demo --interval 60`。演示模式持续轮播并暂停对工作日与时段的判断，直到停止进程。活跃留言依然优先。退出演示后运行普通的 `run --live` 即可恢复作息。

```sh
python -m pet send "今天辛苦啦。" --scene 14_miss_you --minutes 30 --live
python -m pet send "记得喝水。" --at "2030-01-07T15:00" --until "2030-01-07T15:30" --live
python -m pet messages
python -m pet cancel 1 --live
```

发送和撤下的 `--live` 操作会修改队列，并在需要时向设备提交图片。预约前将示例日期替换为实际的未来时间，撤下时将 `1` 换成 `messages` 中的目标编号。时间无时区偏移时按北京时间（UTC+8）解释。正文最多 24 字（含标点），排版后最多三行，可用 `--signature` 添加最多 8 字的署名。

`submitted_not_read_receipt` 仅表示 Dot. API 已接受请求。屏幕是否显示以及是否有人阅读需要单独确认。设备离线或休眠期间，画面更新和撤下可能延后。

## 自定义

| 文件或设置 | 用途 |
| --- | --- |
| `config.json` | 调整工作日、开始和结束时间、提醒和字体。默认周一至周五 09:00–18:00，`date_overrides` 中指定日期为 `false` 表示休息，设为 `true` 表示工作。 |
| `copy.json` | 编辑按日期轮换的中文文案。 |
| `japanese.json` | 编辑日语场景短句；可在配置中将 `japanese_enabled` 设为 `false`。 |
| `assets` 配置项 | 指定场景素材目录。自备图片时使用 [场景编号](pet/core.py) 对应的文件名（如 `01_morning.png`），比例为 37:19。文字覆盖右侧区域。 |
| [`assets/fonts`](assets/fonts/) | 站酷快乐体与 Zen Maru Gothic Medium，以及各自的 OFL 许可文件。 |

## 测试与开发状态

```sh
python -m unittest discover -s tests -v
```

测试使用模拟 API 与内存 SQLite，覆盖作息边界、图片合成、留言状态、请求参数和失败重试。实机联调验证了 API 接受图片提交及设备刷新时间推进。实际屏显、留言到期恢复和长期轮播仍待现场验收。

后续重点包括演示自动结束、临时安静模式、开机自启和异常恢复、自动节假日与补班日，以及预约原地编辑。

## 素材与接口

小八（Hachiware）出自ナガノ创作的《Chiikawa》。[《Chiikawa》官方角色介绍](https://www.anime-chiikawa.jp/)

Python 控制程序位于 [`pet/`](pet/)，14 张场景素材位于 [`hachiware_office_pet_eink/`](hachiware_office_pet_eink/)。

Dot. 官方接口参考见 [图片 API](https://dot.mindreset.tech/docs/service/open/image_api)、[设备状态 API](https://dot.mindreset.tech/docs/service/open/device_status_api) 与 [循环内容列表 API](https://dot.mindreset.tech/docs/service/open/list_device_tasks_api)。
