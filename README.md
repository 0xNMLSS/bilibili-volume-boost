# B站播放器音量突破100%

Tampermonkey userscript: **捷径滑条**，驱动 B站官方「视频音效调节 → 音量增强」（**-12dB ~ +12dB**）。

**v0.3.4：** 只走官方音效（**无 GainNode**）。先**右键播放器画面一次**预热；之后拖左侧条会静默打开并藏起官方音效面板。你从菜单手动点「视频音效调节」时会正常显示。

## Install

1. Install [Tampermonkey](https://tampermonkey.net/)
2. Paste `bilibili_volume_boost.user.js`（`@version` ≥ **0.3.4**，`@run-at document-start`）
3. 打开 BV → **右键画面一次** → 悬停喇叭 → 拖左侧条 → **松手**生效

## Behavior

| 步骤 | 行为 |
|------|------|
| 首次右键播放器 | 预热右键菜单（`[data-action=audio]` 留在 DOM） |
| 拖动侧条 | 调用播放器菜单 handler 静默打开音效面板，`opacity:0` 藏起 |
| 松手 / 滚轮 | 只写官方「音量增强」滑条 |

## Debug

```js
localStorage.setItem('bili-vol-boost:debug', '1');
location.reload();
// then:
__biliVolBoost.setOfficialDb(6)
__biliVolBoost.menuPrimed()
__biliVolBoost.showFxPanel()
```

清旧缓存：

```js
localStorage.removeItem('bili-vol-boost:gain');
localStorage.setItem('bili-vol-boost:db', '0');
location.reload();
```

## Known limits

- 冷启动必须先真实右键一次；合成 `contextmenu` 填不出菜单项
- 藏面板时必须保留 `display:block`
- B站改版菜单 handler / 选择器时可能需更新

## Develop

```bash
py -3 debug/test-silent-fx-open.py
py -3 debug/test-official-shortcut.py
```

## License

MIT
