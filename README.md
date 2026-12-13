# astrbot_plugin_mimo_tts

[![AstrBot](https://img.shields.io/badge/AstrBot-v4.30.0+-blue)](https://github.com/AstrBotDevs/AstrBot)
[![License](https://img.shields.io/badge/license-MIT-blue)](./LICENSE)

基于 [MiMO-V2.5-TTS](https://platform.xiaomimimo.com/docs/usage-guide/speech-synthesis-v2.5) 的精细化语音合成插件，适配 [AstrBot](https://github.com/AstrBotDevs/AstrBot) 聊天机器人框架。

> **⚠️ 免责声明：本项目意在调用mimo-v2.5-tts series的API服务进行文本生成语音（TTS）服务，仅供娱乐使用，请不要将其用于不正当用途以及骚扰他人。**

> 如果你对这个项目有兴趣，可以完整阅读*README.md*，并且关注`提示`板块，我会根据我的测试对提示里面的内容进行补充，希望对每一个爱折腾的你有一定的帮助。遇到问题提交issue并且带上对应的日志也是对我有莫大的帮助，在此表示由衷的感谢。

## 核心特性

- [x]自动语音合成：LLM 回复自动生成语音
- [x]20 种情感：开心、悲伤、愤怒、平静、耳语、惊讶、兴奋、温柔、严肃、浪漫、害怕、厌恶、讽刺、怀旧、俏皮、冷静、焦虑、自豪、柔情、慵懒
- [x]9 种内置音色（含中英文）
- [x]8 个预设：一键切换风格
- [x]方言支持：四川话、粤语、东北话等
- [x]唱歌模式：仅支持 `/sing` 临时触发，避免影响普通 TTS
- [x]笑声 / 停顿 / 呼吸声 / 重音模式
- [x]音量控制：轻声/正常/大声
- [x]语速/音高：0.5-2.0x 语速，-12-+12 音高
- [x]声音克隆 & 设计：支持自定义音色生成与调用
- [x]人格助手 & 风格档案：读取 AstrBot 人格 prompt 一键生成声音风格档案；多个会话可引用同一档案，改档案即同步所有会话（运行时不读人格，不增加延迟）
- [x]输出模式切换：支持 默认 / 设计 / 克隆 三种 TTS 输出来源
- [x]文字同步开关：可控制自动 TTS 时是否同时保留文字消息
- [x]出音来源多选：语音输入强制出音、概率掷骰、自然语言朗读可 OR 共存；自然语言「用语音说/朗读…」直接合成
- [x]创作型语音：LLM 工具 `mimo_story_tts` 先创作正文再朗读（如「用小花的语气读一段睡前小故事」）
- [x]文本分段 TTS：长文本自动切分，每段独立掷骰出语音，命中段=文字+语音、未命中段=纯文字兜底（可配置丢弃），配合文字异步发送实现「先文字后语音」
- [x]LLM 音色润色：调用 LLM 为文本注入 MiMO 音频标签，增强语音表现力
- [x]Voice Studio WebUI：内置可视化管理界面，支持语音合成、音色管理、插件配置、会话管理；音色页可对克隆/设计风格池做 JSON 批量导入（合并/覆盖，兼容旧格式键名）
- [x]配置即时落盘：Dashboard / Studio / 命令三处写入同步保存，重启或热重载不丢失；保存只提交改动字段
- [x]错误原因透出：接口失败时直接返回具体报错原因
- [x]多用户独立：每人独立设置，互不干扰

[安装](#安装) · [命令列表](#命令列表) · [更新日志](#更新日志)· [提示](#作者的怪想法)

> **⚠️ 免责声明：本项目使用mimo-v2.5、mimo-v2.5-pro、GPT-5.4、longcat-v2-preview生成，插件生成过程个人只对插件需要生成的内容与报错对其进行指正，我会在各个版本的更新日志中指出该对应版本使用的大模型。**

## 安装


请在 **AstrBot 插件** 内使用本仓库地址下载安装本插件。

> 本版本起声明 `astrbot_version: ">=4.30,<5"`：AstrBot 4.30.1+ 会在安装时校验该范围，低于 4.30 的核心会直接拒绝安装；4.30 要求 **Python 3.12+**。

安装后在插件管理中启用并配置插件。

## 快速开始

1. **填 API Key**：插件配置 →「API 设置」→ 填入 `api_key`（MiMO 开放平台获取）并保存；
2. **直接体验**：默认开启自动 TTS（LLM 回复自动生成语音）；`/mimo_say 你好呀` 手动合成，`/tts_help` 查看常用命令；
3. **进阶玩法**：`/presetlist` 一键预设风格、`/sing 小星星亮晶晶` 唱歌（风格库见「唱歌优化」）、`/voicegen 温柔甜美` 一键创建设计音色、`/voiceclone <ID> <音频路径>` 声音克隆；想要「发语音才回语音」就在输出设置的「出音来源」只勾「语音输入」，想要概率出音再勾「触发概率掷骰」，需要口令朗读则勾「自然语言朗读」；要让模型先编故事再读，开启「创作型语音」并在 AstrBot 工具面板启用 `mimo_story_tts`；
4. **可视化操作**：Voice Studio 插件页面支持试听、音色/配置/会话管理、日志查看。

## 配置

> 补充说明：v1.3.0之后本插件支持在鉴权上同时兼容 `api-key` 与 `Authorization: Bearer <API_KEY>` 两种请求头写法，以适配 MiMO 原生平台和部分 OpenAI / NewAPI 兼容代理；原有 `api-key` 方式仍然保留。

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `api_key` | MiMO API Key（必填） | - |
| `api_base_url` | API 地址 | `https://api.xiaomimimo.com/v1` |
| `model` | 默认模型名称 | `mimo-v2.5-tts` |
| `default_voice` | 默认音色 | `mimo_default` |
| `audio_format` | 输出格式(mp3/wav/ogg) | `wav` |
| `auto_tts` | 自动拦截 LLM 输出 | `true` |
| `adaptive_triggers` | 出音来源多选（OR 共存）：`voice_input`=语音输入强制出音；`nl_voice`=自然语言朗读「用语音说/朗读…」；`dice`=按 `probability` 掷骰 | `["voice_input"]` |
| `stream_llm_tts_compat` | AstrBot 流式输出下仍自动补音（文字平台直播，全文一条音；与分段二选一） | `true` |
| `tts_stream_synthesis` | MiMO TTS API 流式合成（实验；仅 default 非唱歌路径，失败降级非流式） | `false` |
| `stream_tts_timeout` | 流式合成总超时（秒，最小 5） | `60` |
| `send_text_with_tts` | 自动 TTS 时是否同步发送文字 | `true` |
| `send_text_async` | 文字异步发送（文字先发、语音后台补发；仅非流式） | `false` |
| `probability` | 自动配音触发概率（勾选 `dice` 出音来源后生效；与分段概率相乘） | `0.8` |
| `min_text_length` | 最小朗读字数（低于则跳过自动 TTS） | `5` |
| `max_text_length` | 最大朗读字数（超出则跳过；>= 最小值+1） | `500` |
| `default_speed` | 默认语速 | `1.0` |
| `default_pitch` | 默认音高 | `0` |
| `emotion_override` | 情感覆盖(auto=自动) | - |
| `style_hint` | 全局风格提示（并入 user 控制通道） | - |
| `breath_enabled` | 呼吸声 | `false` |
| `stress_enabled` | 重音模式 | `false` |
| `laughter_enabled` | 笑声 | `false` |
| `pause_enabled` | 停顿模式 | `false` |
| `tts_example_inject` | 普通 TTS 风格示例注入（P2：按情感匹配示例池并入 user 通道；默认关） | `false` |
| `tts_output_mode` | TTS 输出来源模式（default/design/clone） | `default` |
| `clone_enabled` | 启用声音克隆（隐藏项，默认开） | `true` |
| `design_enabled` | 启用声音设计（隐藏项，默认开） | `true` |
| `design_model` | 音色设计模型 | `mimo-v2.5-tts-voicedesign` |
| `design_voice_description` | 设计音色描述：可填 style_examples 分类名精确引用（如"温柔甜美"，自动补全词表提示+画面感示例，快速切换），或自由描述（官方词自动匹配示例池） | - |
| `design_style_pool` | 设计音色风格控制池（JSON：name/description；留空回退全局描述）。配置页与音色管理页同源，音色页支持合并/覆盖两种批量导入 | `[]` |
| `style_examples` | 风格示例池（导演模式先导，JSON：name/words/examples；design 描述命中风格词时自动并入参考示例） | 内置 6 类 |
| `director_enabled` | 启用导演模式（/direct + WebUI 控制台；注入 default/克隆/唱歌） | `false` |
| `director_parse_llm` | LLM 自由解析（内置场景/三维稿未命中时） | `false` |
| `director_parse_llm_provider` | 导演解析专用 LLM Provider（留空回退润色→当前对话） | 空 |
| `director_parse_prompt` | 导演解析提示词（`{text}` 占位；留空用内置模板） | 空 |
| `director_timeout` | 导演解析超时（秒，0=不限） | `8` |
| `director_cache_ttl` | 导演解析缓存（秒，0=关闭） | `300` |
| `director_characters_enabled` | 启用角色库（`/direct <角色名>`、WebUI 角色下拉） | `false` |
| `character_voice_policy` | 角色音色策略：`keep` / `force` | `keep` |
| `character_mode_policy` | 角色输出模式策略：`keep` / `bind`（design 不绑定） | `keep` |
| `character_require_voice` | 角色强制绑定音色（新建/编辑时校验） | `true` |
| `director_characters` | 角色库（JSON 数组；保存即生效） | 内置示例 |
| `clone_model` | 音色克隆模型 | `mimo-v2.5-tts-voiceclone` |
| `clone_voice_id` | 克隆音色 ID | - |
| `clone_style_prompt` | 克隆音色自然语言风格控制 | - |
| `clone_audio_tags` | 克隆音色音频标签控制 | - |
| `clone_style_pool` | 克隆音色风格控制池（JSON：name/style/audio_tags；留空回退全局）。配置页与音色管理页同源，保存即落盘；音色页支持合并/覆盖两种批量导入 | `[]` |
| `sing_voice` | 唱歌模式默认音色（预置音色名或风格库组名，组名自动用其绑定 voice） | 空（使用当前音色） |
| `sing_styles` | 唱歌风格库（JSON，内置"小雪/小花"双组预设；tags 演绎词；style_tags 风格标签词；voice/speed/pitch 可选预设） | 内置示例 |
| `sing_lyrics_polish` | 唱歌歌词 LLM 润色（关闭零影响） | `false` |
| `sing_polish_llm_provider` | 唱歌润色 LLM Provider（留空回退通用润色 Provider） | 空 |
| `sing_style_source` | 风格注入源（prompt=user 自然语言描述，默认，官方唱歌风格通道；tag=assistant 风格标签注入，实验；off=关闭风格注入） | `prompt` |
| `sing_polish_timeout` | 润色 LLM 超时（秒，0=不限） | `20` |
| `sing_polish_cache_ttl` | 润色结果缓存（秒，0=关闭）；key 含模板/例句指纹，改 `sing_direct_prompt`/`sing_tag_prompt`/`style_examples` 后立即换缓存 | `600` |
| `sing_tag_prompt` | 风格标签筛选提示词（专业筛选专家，`{style}`/`{text}` 占位符；留空用内置新模板） | 内置模板 |
| `sing_direct_prompt` | 演唱描述提示词（user 通道，专业演唱指导，`{text}`/`{style}` 占位符；留空用内置新模板） | 内置模板 |
| `nl_sing_enabled` | 自然语言触发唱歌（正则快路径） | `false` |
| `nl_sing_cooldown` | 自然语言唱歌冷却（秒，0=不限） | `30` |
| `nl_sing_tool` | NL 唱歌 LLM 工具兜底（与 nl_sing_enabled 同开） | `false` |
| `creative_enabled` | 启用创作型语音（LLM 工具 `mimo_story_tts`；需在 AstrBot 工具面板启用该工具） | `false` |
| `creative_llm_provider` | 创作 LLM Provider（留空用当前对话模型） | 空 |
| `creative_prompt` | 创作提示词模板（`{brief}`=创作要求、`{length}`=篇幅；留空用内置模板） | 内置模板 |
| `creative_max_chars` | 创作正文长度上限（字，50~2000，超出按句末截断且不切断标签） | `220` |
| `creative_inline_tags` | 创作直出语气标签（提示词直接产出 `(风格)`/`[标签]`，跳过二次润色，省一次 LLM 往返；关闭恢复旧链路） | `true` |
| `creative_cooldown` | 创作语音冷却（秒，0=不限） | `30` |
| `creative_timeout` | 创作 LLM 超时（秒，0=不限，超时放弃本次创作与语音） | `30` |
| `enable_segmentation` | 启用文本分段 TTS（**仅非流式**；与流式自动 TTS 为二选一，流式下降级全文单音） | `false` |
| `segment_pattern` | 分段规则（sentence/paragraph/comma/mixed） | `sentence` |
| `segment_max_count` | 分段数量上限 | `10` |
| `segment_voice_probability` | 分段语音输出概率（0.0~1.0，每段独立掷骰） | `1.0` |
| `segment_text_fallback` | 无语音段（未命中/合成失败）纯文字兜底，关闭则丢弃 | `true` |
| `enable_voice_polish` | 启用 LLM 音色润色 | `false` |
| `display_polished_text` | 展示文字用润色后文本（与语音内容一致，兜底小模型改写原文） | `false` |
| `polish_llm_provider` | 润色 LLM Provider（留空用当前模型） | - |
| `polish_prompt` | 润色提示词（专业语音润色专家，`{text}` 为原文占位符；留空用内置新模板） | - |
| `polish_timeout` | 润色 LLM 超时（秒，0=不限）；超时降级为原文直接合成，避免推理型模型长时间思考拖慢语音 | `8` |
| `optimize_text_preview` | 官方智能润色（仅设计模式，与 LLM 润色二选一） | `false` |
| `persona_enabled` | 启用人格助手（WebUI 读取 AstrBot 人格一键生成风格档案；运行时不读人格，不增加任何延迟） | `true` |
| `persona_llm_provider` | 人格编译 LLM Provider（留空用当前对话 Provider） | - |
| `persona_compile_timeout` | 人格编译超时（秒，0=不限；编译是按钮触发的一次性动作） | `15` |
| `voice_profiles` | 风格档案池（JSON；WebUI 音色页可视化编辑。会话按 `profile_id` 引用，改档案即同步所有引用它的会话） | `[]` |
| `temperature` | 采样温度（0.0~1.5，TTS 建议 0.6） | `0.6` |
| `top_p` | 核采样阈值（0.01~1.0） | `0.95` |
| `timeout` | API 请求超时（秒） | `60` |
| `max_retries` | 失败重试次数 | `2` |
| `enable_plugin_log` | 启用插件日志（WebUI 日志页，7 天滚动；改动需重载插件） | `false` |
| `preset_gentle_female` | 预设·温柔女生 描述词 | 内置 |
| `preset_serious_male` | 预设·严肃男声 描述词 | 内置 |
| `preset_cute_girl` | 预设·可爱女孩 描述词 | 内置 |
| `preset_storyteller` | 预设·讲故事 描述词 | 内置 |
| `preset_news_anchor` | 预设·新闻播报 描述词 | 内置 |

### 输出模式说明

- `default`：使用插件默认音色或当前选中的普通内置音色。
- `design`：优先使用当前已登记的设计音色描述，或配置中的 `design_voice_description` 进行合成。
- `clone`：优先使用 `clone_voice_id` 对应的本地参考音频，或当前选中的已登记克隆音色进行合成。

可通过命令 `/ttsswitch <default|design|clone>` 在运行时快速切换。

## 预置音色列表

使用时，可在 `{"audio": {"voice": "mimo_default"}}` 中设置预置音色。

| 音色名 | Voice ID | 语言 | 性别 |
|--------|----------|------|------|
| MiMo-默认 | mimo_default | 因部署集群而异，中国集群默认为冰糖 | - |
| 冰糖 | 冰糖 | 中文 | 女性 |
| 茉莉 | 茉莉 | 中文 | 女性 |
| 苏打 | 苏打 | 中文 | 男性 |
| 白桦 | 白桦 | 中文 | 男性 |
| Mia | Mia | 英文 | 女性 |
| Chloe | Chloe | 英文 | 女性 |
| Milo | Milo | 英文 | 男性 |
| Dean | Dean | 英文 | 男性 |

## 命令列表

### 即时合成
```
/mimo_say <文本> [-emotion 情感] [-speed 速度] [-pitch 音高] [-voice 音色]
                [-breath on/off] [-stress on/off] [-dialect 方言] [-volume 音量]
```

### 唱歌
```
/sing [-音色名] [-s 风格组] [-p "提示词"] <歌词>
/sing (风格) <歌词>
```

> 唱歌模式仅由 `/sing` 单次触发，执行后自动恢复原始设置。音色优先级：命令参数 > 风格组绑定 voice > 当前用户音色 > 插件配置 `sing_voice`。
>
> **风格优先级链**：`-p` 提示词 / `(风格)` 括号词（同级叠加）> `-s` 风格组 > 会话风格组（`/singstyle set`）> 仅 `(唱歌)` 标签（自动注入，无全局兜底）。`-p` 覆盖组内风格描述但组内静态标签与绑定音色仍生效。
>
> 风格组在插件配置「唱歌优化」的 `sing_styles` 中定义（JSON）：`[{"name":"小雪","style":"声音清澈，温柔甜美","tags":"轻笑","voice":"茉莉"}]`。各字段：`tags` 演绎词（顿号分隔，转为 user 通道自然语言指令"演唱中自然融入轻笑"，不进入歌词）；`style_tags` 风格标签词（顿号分隔，`tag` 模式实验性注入）；`voice` 组绑定音色（可省略）；`speed`（0.5~2.0）/ `pitch`（整数半音）组内演绎参数（可省略）。
>
> **风格表达（双通道）**：默认「prompt」模式——风格与演唱质感由 **user 自然语言通道**表达（官方唱歌风格通道）：组 `style` 描述 + 画面感演唱描述（开启歌词润色时由 LLM 生成，官方示例同构："像…一样"+节奏收尾）。「tag」模式（已收窄）：实测矩阵（v2.2.0）证明唱歌模式**不识别** `(唱歌 词…)` 任何风格标签组合——`(唱歌 温柔 甜美)`/`(唱歌 温柔，甜美)` 朗读+异常发音、`(唱歌)(温柔)(甜美)` 前半段杂音、`(唱歌 温柔)` 感情朗读，仅纯 `(唱歌)` 正常唱歌——故 tag 模式现仅收集风格词记日志、不注入（效果同 off）；`style_tags` 字段与官方词表漏斗保留，供未来非唱歌场景（voicedesign/clone）复用。`sing_style_source` 三态（`prompt` 默认 / `tag` 已收窄 / `off` 仅 (唱歌)）。

#### 关于唱歌与语速/音高（官方文档对齐说明）

官方文档**未说明**唱歌模式支持语速/音高/情感参数（"语速可灵活调整"的原文上下文是普通播报）。插件提供两条实验性路径，均走官方"自然语言控制"通道、效果以实测为准：① 会话级 `/speed`/`/pitch` 一并注入唱歌控制指令；② **风格组预设**——`sing_styles` 每项可加 `"speed": 1.1`（0.5~2.0）与 `"pitch": 2`（-12~12），选中该组唱歌时自动覆盖（仅本次合成、不持久化）。

### 自然语言触发唱歌（可选）

开启「唱歌优化」中的 `自然语言触发唱歌` 后，@机器人 说以下句式直接演唱（无需斜杠命令，零 LLM 依赖）：

```text
@bot 用小雪的声线唱 晚风轻拂过脸庞，轻轻吹过了脸颊   → 用风格组"小雪"演唱
@bot 用茉莉的声音唱 小星星亮晶晶                     → 用预置音色"茉莉"演唱
@bot 唱一首晚风轻拂过脸庞，轻轻吹过了脸颊             → 默认链路演唱
```

> 防误触：风格/音色名需已存在（未命中会回复可用列表）；无风格句式要求歌词 ≥4 字且非疑问句（"你会唱歌吗"不触发）；同一对话有冷却（默认 30 秒）。
>
> 再开启「NL 唱歌 LLM 工具兜底」后，正则未命中的自由措辞（如"来一段小雪唱的"）由 LLM 工具解析演唱（后台合成不阻塞回复，未命中风格名自动作为一次性提示词）。需确认 WebUI 工具面板中 `mimo_sing_song` 已启用。

### 创作型语音（可选）

需要 LLM 先按你的要求创作内容、再把内容读出来时使用。它与「用语音说…」的显式朗读不同：显式朗读的正文是用户给的、不允许改写；创作型的正文由 LLM 生成。

开启「创作型语音」后，在 AstrBot WebUI 的工具面板启用 `mimo_story_tts`，然后：

```text
@bot 用小花的语气读一段睡前小故事
@bot 编一段 200 字左右的深夜电台开场白
```

- 工具参数：`brief`（创作要求）、`length`（short/medium/long）、`style`（可选风格词，同时并入创作提示词与 TTS 风格控制）。
- 执行顺序：后台由 LLM 创作正文 → 写入当前对话历史 → 先发文字、再合成语音。
- 防刷：同一对话有冷却（默认 30 秒），正文长度有上限（默认 220 字）；创作失败不发语音。
- 不做正则快路径：「创作 vs 朗读」只能靠内容是否已给全判断，交给 LLM 工具解析更稳。

### 导演模式（可选）

在插件配置「导演模式」中打开 **启用导演模式** 后：

```
/direct 深夜电台                 # 会话常驻（sticky，持续生效）
/direct once 哄睡                # 仅下一次（pending，优先于常驻，用尽回落）
/direct 小茵                     # 应用角色库角色（需开启「启用角色库」）
/direct                          # 查看当前场景（两层分别显示）
/direct off                      # 清除常驻 + 一次性（有快照时恢复音色/模式）
/direct off sticky|pending       # 只清一层；两层都空后才恢复快照
/char                            # 列出角色库；/char show <名> 查看
/char add|set|del <名>           # 管理员：维护角色（写回配置 JSON，保存即生效）
```

- **双层**：会话常驻与「仅下一次」可同时存在；`once` 用尽后自动回到常驻场景  
- **角色库**（v2.4.1）：配置「导演模式 → 角色库」JSON 权威，**保存即生效**；`/direct <角色名>` 应用  
- **音色/模式策略**：`character_voice_policy`（keep/force）、`character_mode_policy`（keep/bind）；改动前写快照  
- 内置场景：深夜电台 / 哄睡 / 元气早安 / 古风叙事 / 新闻播报 / emo 独白  
- 也可粘贴三维稿：`角色：…` / `场景：…` / `指导：…`  
- 开启 **LLM 自由解析** 后可直接输入自然语言场景描述  
- 注入 **default / 克隆 / 唱歌** 的 user 控制通道；**design 不注入**  
- **Voice Studio**：合成页「导演模式（控制台）」与会话管理编辑区均可应用/分层清除；列表展示「常驻：… · 一次性：…」与进入前快照，与命令同一会话状态  

### 唱歌风格组（管理）
```
/singstyle            # 查看当前对话风格设置（= show）
/singstyle show       # 同上
/singstyle list       # 列出全部风格组
/singstyle set <组名>  # 切换本对话风格组（持久）
/singstyle reset      # 恢复跟随全局
```

> 会话级隔离：不同对话可各自选择不同风格组（不选 = 跟随默认唱歌链路）。开启 `sing_lyrics_polish` 后，唱歌前会调用 LLM 生成**画面感演唱描述**（默认 user 通道，注入控制指令，歌词保持纯净；实测唱歌中 `[]` 音频标签会被当作歌词唱出，故歌词文本永不插入标签）。

### 20 种情感
```
/emotion <情感名|auto|off>
/emotions   # 列出所有情感
```

**情感列表（简体中文）**：开心、悲伤、愤怒、平静、耳语、惊讶、兴奋、温柔、严肃、浪漫、害怕、厌恶、讽刺、怀旧、俏皮、冷静、焦虑、自豪、柔情、慵懒

**对应参数值**：`happy`、`sad`、`angry`、`neutral`、`whisper`、`surprised`、`excited`、`gentle`、`serious`、`romantic`、`fearful`、`disgusted`、`sarcastic`、`nostalgic`、`playful`、`calm`、`anxious`、`proud`、`tender`、`lazy`

### 语速 / 音高
```
/speed <0.5~2.0>
/pitch <-12~+12>
```

### 呼吸声 / 重音
```
/breath <on|off>
/stress <on|off>
```

### 方言
```
/dialect <方言名|off>
# 示例: /dialect 四川话、/dialect 粤语、/dialect 东北话
```

### 音量
```
/volume <轻声|正常|大声|off>
```

### 笑声 / 停顿
```
/laughter <on|off>
/pause <on|off>
```

### 音色
```
/voice [音色ID]           # 查看/切换音色
/voices                    # 列出所有内置音色
/ttsswitch <模式>          # 切换 default / design / clone 输出模式
/voiceclone <ID> <路径>    # 声音克隆（可选: /voiceclone <音色名> 切换 /cancel <音色名> 删除）
/voiceclone（无参数）       # 列出所有已注册的克隆音色
/voicegen <ID> <描述>      # 声音设计（描述可填 style_examples 分类名，自动启用词表提示+画面感例句）
/voicegen <分类名>         # 示例池分类名一键注册并切换设计音色（如 /voicegen 温柔甜美）
/voicegen cancel <音色名>  # 取消注册设计音色（当前使用中自动回退默认音色）
```

#### 声音设计（VoiceDesign）

- 当前按官方能力接入 `mimo-v2.5-tts-voicedesign` 模型。
- 插件配置中的"设计音色描述"用于全局控制设计音色风格。
- 使用 `/voicegen <ID> <描述>` 可生成新的设计音色，并同步更新配置中的设计音色信息。
- `mimo-v2.5-tts-voicedesign` 会直接读取 `user` 消息中的音色描述文本来生成定制音色，不依赖普通 TTS 的预置 `audio.voice`。
- 当输出模式切换为 `design` 时，插件会改用 `design_model` 发起合成，并优先采用当前设计音色描述或配置中的 `design_voice_description`。
- 若使用 `/voicegen <ID> <描述>`，插件会记录这条描述，之后切到 `design` 模式时可继续按该描述进行设计音色朗读。
- **一键注册（v2.2.4）**：`/voicegen <分类名>`（如 `/voicegen 温柔甜美`）——未注册但精确命中风格示例池分类名时，自动登记为设计音色并切换（方案 A：完整词表提示+画面感例句随示例池条目自动生效）；已注册后再执行走普通切换，不重复注册。示例池 6 类风格一键变成可切换的设计音色（`/voice 温柔甜美` 直接切）。
- **删除（v2.2.4）**：`/voicegen cancel <音色名>` 取消注册设计音色；当前正在使用该音色时自动回退默认音色、输出模式切回「默认」。
- **WebUI 试听一键保存（v2.2.5）**：Voice Studio 合成页选择「设计」模式后出现「设计描述」输入框——改描述即实时试听（`/tts` 接口按 `design_description` override，仅本次合成不落库）；试听满意点「保存为设计音色」（ID 留空用描述）→ 注册并自动选中，随时在「音色」下拉切换回听。调描述 → 试听 → 保存，设计音色体验闭环。
- **设计音色风格控制池（v2.2.9）**：配置面板「声音设计 → 设计音色风格控制池（JSON）」是 design 音色描述的权威配置点（与「唱歌风格库」同款 JSON 编辑器：`name`=设计音色 ID、`description`=音色描述，**可填「风格示例池」分类名如「温柔甜美」精确引用**，留空 = 用全局 `design_voice_description`）——改配置即合成生效；`/voicegen` 与 WebUI「保存为设计音色」写入同一配置池，双向联动；音色管理页「设计音色风格控制池」区块可行内编辑并复制整池 JSON 备份。该池 + 风格示例池 + 克隆音色风格控制池构成导演模式素材库（角色/场景/指导三维刻画可直接引用）。

#### 声音克隆（VoiceClone）

- 当前按官方能力接入 `mimo-v2.5-tts-voiceclone` 模型。
- 使用 `/voiceclone <ID> <本地音频路径>` 可登记一个"本地参考音频音色"。
- **在v2.0.0版本更新之后，可以通过 `plugin-page` 页面上传需要克隆的音色，并自动注册音色ID且将文件放置对应位置，然后在启用插件的适配器发送 `/voiceclone my_clone` 即可使用该克隆音色**
- **推荐上传位置：AstrBot 数据目录下的 `data/plugin_data/astrbot_plugin_mimo_tts/clone/` 文件夹。**
- 插件启动时会自动创建该 `clone/` 目录，可直接把待克隆音频放进去使用。
- 推荐流程如下：
  1. 将参考音频上传/放入 AstrBot 的 `data/plugin_data/astrbot_plugin_mimo_tts/clone/` 文件夹；
  2. 例如文件实际放置为 `data/plugin_data/astrbot_plugin_mimo_tts/clone/sample.wav`；
  3. 然后执行 `/voiceclone my_clone clone/sample.wav` 完成登记；
- 按 AstrBot 插件开发规范，大文件应尽量放在 `data/plugin_data/{plugin_name}/` 下，因此 clone 参考音频现在也按该规范存放，而不是继续放在插件代码目录中。
- 已加入本地文件存在性、文件类型、最小体积校验。
- `/voiceclone` 不会再调用不存在的"预注册接口"；插件会在真正合成时，将参考音频转成 `data:{MIME_TYPE};base64,...` 后通过 `chat/completions` 的 `audio.voice` 传给官方 `mimo-v2.5-tts-voiceclone` 模型。
- 执行 `/voiceclone` 后，插件会自动记录该参考音频路径，并可配合 `/ttsswitch clone` 进入克隆输出模式。
- 支持通过以下两个配置项细化克隆音色的输出风格（现可以通过开启LLM 音色润色功能自动调用）：
  - `clone_style_prompt`：自然语言风格控制（v2.2.0 起描述中的官方风格词如"温柔/磁性"自动提取并追加分类结构化提示；可填 `style_examples` 分类名如「温柔甜美」精确引用示例池条目）
  - `clone_audio_tags`：音频标签控制
- 若这两个配置留空，则保持官方 API 默认行为，不额外注入控制文本。
- **WebUI 试听一键保存（v2.2.6）**：Voice Studio 合成页克隆模式下，「克隆音色风格控制」输入框随当前所选音色联动显示其专属风格（无则显示全局），实时试听、仅本次合成；点「保存为音色风格」将当前风格保存为该克隆音色的专属风格。
- **克隆音色风格控制池（v2.2.7/v2.2.8；v2.4.7 起 Voice Studio 配置页同步提供该 JSON 编辑器）**：**配置面板「声音克隆 → 克隆音色风格控制池（JSON）」是 per-voice 风格/标签的权威配置点**（与「唱歌风格库」同款 JSON 编辑器：`name`=克隆音色 ID、`style`=风格控制、`audio_tags`=音频标签，留空 = 用全局）——改配置即合成立即生效；WebUI 合成页/音色管理页的保存写入同一配置池，双向联动；音色管理页风格控制池区块可行内编辑并复制整池 JSON 备份。
- `/voiceclone` 还支持以下子命令：
  - `/voiceclone <音色名>`：快速切换到已注册的克隆音色（无需重新指定音频路径）。
  - `/voiceclone cancel <音色名>`：取消注册某个克隆音色；若当前用户正在使用该音色，会自动回退为默认音色；若该音色是配置中的 `clone_voice_id`，会一并清理（v2.2.6）。
  - `/voiceclone`（无参数）：列出当前所有已注册的克隆音色。

##### VoiceClone 快速示例

```text
AstrBot/
├─ data/
│  └─ plugin_data/
│     └─ astrbot_plugin_mimo_tts/
│        └─ clone/
│           └─ sample.wav
```

```bash
/voiceclone my_clone clone/sample.wav
/ttsswitch clone
/mimo_say 这是一段使用克隆音色生成的测试语音
```

### 预设
```
/preset [预设名]     # 查看/应用预设
/presetlist          # 列出所有预设
```

| 预设名 | 情感 | 语速 | 音高 | 音色 |
|--------|------|------|------|------|
| default | neutral | 1.0 | 0 | mimo_default |
| gentle_female | gentle | 0.95 | +2 | 冰糖 |
| energetic | excited | 1.2 | +1 | 茉莉 |
| news_anchor | serious | 1.05 | 0 | 苏打 |
| bedtime_story | gentle | 0.85 | +1 | 茉莉 |
| sad_comfort | tender | 0.9 | -1 | 白桦 |
| dramatic | angry | 1.1 | +2 | Dean |
| whisper_secret | whisper | 0.8 | -2 | Chloe |

### 其他
```
/ttsformat <mp3|wav|ogg>   # 设置音频格式
/tts_help                  # 快速查看常用指令
/ttsconfig                  # 查看配置
/ttsconfig reset            # 重置个人设置
/tts_restore               # 将当前对话配置恢复为插件默认设置
/tts_<on/off>              # 关闭或重新开启当前对话自动 TTS
/text <on|off>              # 当前对话内控制自动 TTS 是否同步发送文字
/ttsinfo                    # 插件信息
/ttsraw <文本>              # 纯文本合成（不带情感）
```

### 命令总览

| 命令 | 简要描述 | 仅管理员 |
|------|---------|:--------:|
| `/mimo_say` | 即时合成语音 | 否 |
| `/sing` | 唱歌模式（-音色/-s 风格组/-p 提示词/括号简写） | 否 |
| `/direct` | 导演模式场景（会话常驻 sticky / once pending / 角色名 / off [sticky\|pending]；需配置开启） | 否 |
| `/char` | 导演角色库查询（list/show；add/set/del 仅管理员） | 查询否 / 管理是 |
| `/singstyle` | 唱歌风格组管理（show/list/set/reset） | ✅ |
| `/ttsinfo` | 查看插件版本与功能信息 | 否 |
| `/ttsraw` | 纯文本合成（不带情感） | ✅ |
| `/tts_off` | 关闭当前对话自动 TTS | ✅ |
| `/tts_on` | 开启当前对话自动 TTS | ✅ |
| `/text` | 控制自动 TTS 是否同步发送文字 | ✅ |
| `/tts_help` | 快速查看常用 TTS 指令 | ✅ |
| `/tts_restore` | 将当前对话配置恢复为插件默认设置 | ✅ |
| `/emotion` | 设置情感 | ✅ |
| `/emotions` | 列出所有支持的情感 | ✅ |
| `/speed` | 设置语速 | ✅ |
| `/pitch` | 设置音高 | ✅ |
| `/breath` | 开关呼吸声 | ✅ |
| `/stress` | 开关重音模式 | ✅ |
| `/dialect` | 设置方言口音 | ✅ |
| `/volume` | 设置音量 | ✅ |
| `/laughter` | 开关笑声 | ✅ |
| `/pause` | 开关停顿模式 | ✅ |
| `/preset` | 查看/应用预设 | ✅ |
| `/presetlist` | 列出所有预设 | ✅ |
| `/voice` | 查看/切换音色 | ✅ |
| `/voices` | 列出所有内置音色 | ✅ |
| `/ttsswitch` | 切换 TTS 输出模式 | ✅ |
| `/voiceclone` | 声音克隆 | ✅ |
| `/voicegen` | 声音设计（分类名一键注册 / cancel 删除） | ✅ |
| `/ttsformat` | 设置音频输出格式 | ✅ |
| `/ttsconfig` | 查看当前会话 TTS 配置 | ✅ |

> 管理员名单由 AstrBot WebUI 控制，插件仅做权限校验。

### 自动 TTS 文字同步说明

- 插件配置项 `send_text_with_tts` 用于控制：自动 TTS 触发时，是否在发送语音的同时保留原始文字消息。
- 开启时：保持原有行为，文本 + 语音同时发送。
- 关闭时：插件会尽量只保留语音输出，以减少对话中消息过多的问题。
- `/tts_off` 与 `/tts_on` 作用于**当前对话**，并会持久化保存该对话的自动 TTS 开关状态。
- `/tts_on` 只会恢复当前对话的自动 TTS，不会改动插件配置面板中的全局 `auto_tts` 开关。
- `/text on|off` 可在**当前对话**内临时覆盖 `send_text_with_tts` 的实际生效结果，不会改动插件配置面板中的全局 `send_text_with_tts` 开关。

### 报错说明

- 当前版本已增强接口失败提示。
- 当 TTS 合成、声音设计、声音克隆调用失败时，插件会尽量直接返回接口错误原因，便于排查配置、鉴权或请求参数问题。

## 使用示例

```bash
# 开心地说一段话
/mimo_say 今天天气真好啊！ -emotion happy

# 用粤语低声说话
/mimo_say 你好呀 -dialect 粤语 -volume 轻声 -emotion whisper

# 应用睡前故事预设
/preset bedtime_story
/mimo_say 从前有一座山，山里有一座庙...

# 唱歌模式
/sing 小星星，亮晶晶，满天都是小星星

# 唱歌模式指定音色
/sing -冰糖 小星星，亮晶晶，满天都是小星星

# 唱歌模式用风格组（需先在配置 sing_styles 添加）
/sing -s 小雪 晚风轻拂过脸庞，轻轻吹过了脸颊

# 唱歌模式一次性提示词 / 括号简写
/sing -p "欢快地" 小星星，亮晶晶
/sing (温柔) 晚风轻拂过脸庞，轻轻吹过了脸颊

# 快速切换参数
/mimo_say 滚！ -emotion angry -speed 1.3 -stress on

# 声音设计：示例池分类名一键注册并切换（方案 A：词表提示+画面感例句自动生效）
/voicegen 温柔甜美

# 声音设计：自定义描述注册
/voicegen 我的声音 像薄荷糖一样清新

# 取消设计音色注册（当前使用中自动回退默认音色）
/voicegen cancel 我的声音
```

## 控制维度总览

| 维度 | 参数 | 范围 | 说明 |
|------|------|------|------|
| 情感 | `-emotion` | 20 种 | 开心/悲伤/愤怒/耳语等 |
| 语速 | `-speed` | 0.5~2.0 | 倍速 |
| 音高 | `-pitch` | -12~+12 | 半音偏移 |
| 呼吸声 | `-breath` | on/off | 自然呼吸音效 |
| 重音 | `-stress` | on/off | 重点词加重 |
| 唱歌 | `/sing` | on | 演唱模式 |
| 方言 | `-dialect` | 自由文本 | 四川话/粤语等 |
| 音量 | `-volume` | 轻声/正常/大声 | 音量控制 |
| 笑声 | `-laughter` | on/off | 自然笑声 |
| 停顿 | `-pause` | on/off | 句间停顿 |

## 技术说明

- API 认证使用 `api-key` 头（符合官方规范）
- 控制指令放在 `user` role，待合成文本放在 `assistant` role
- 支持 mp3/wav/ogg 音频格式
- 每用户独立设置，支持内联参数覆盖

## 配置保存与持久化

- 插件配置由 AstrBot 托管在 `data/config/<插件名>_config.json`；**Dashboard、Voice Studio、命令**三处写入都会立即落盘，重启或热重载不丢失。
- Voice Studio 保存时只提交改动字段，避免用旧表单覆盖 Dashboard 的较新改动；两处读取前都会先与磁盘对齐。
- 首次安装即写入完整默认值（润色/唱歌提示词、两组唱歌风格、6 类风格示例、示例角色），无需手动填模板。
- 升级迁移（如旧 `nl_voice_command`、字符串型 `adaptive_triggers`）会自动转写并落盘。

## 安全机制

- 路径白名单：`/voiceclone` 与 `/voicegen` 在存储音频文件路径前，会将用户输入经 `resolve()` 后校验是否位于允许目录（`data/plugin_data/astrbot_plugin_mimo_tts/clone/`）内，防止目录穿越攻击。
- 配置引用一致性：插件运行时通过 `set()` 写入的配置项始终可被 `get()` 读回，避免热更新后配置脱钩。
- 磁盘清理可靠性：自动清理过期合成文件时始终使用绝对路径，避免相对路径导致的清理失效。
- 资源释放：插件卸载时自动关闭 HTTP session 等资源，避免连接泄漏。

## 更新日志

- 2026-10-31，**v2.4.7** 更新：配置持久化修复（Issue #13，WebUI/命令写入即落盘）、Studio 配置页补齐克隆音色风格池与改动字段提交、配置读取/类型加固、默认模板单一来源与 schema 漂移自检；详见 CHANGELOG.md。

- 2026-10-28，**v2.4.6** 更新：MiMO TTS API 流式合成接线与分片拼接修复、Issue #11 智能自适应模式（`smart_auto_tts_mode` + `adaptive_triggers` 多选，含 NL 语音朗读）、导演控制面同源注入；详见 CHANGELOG.md。

- 2026-09-15，**v2.4.1** 更新：导演角色库（配置 JSON 权威 + `/direct 角色名` + `/char` 管理）、音色/模式绑定策略与 `director_snapshot`、分层清除、Voice Studio 会话编辑导演区与合成页控制台对齐；详见 CHANGELOG.md。

- 2026-09-12，v2.4.0 更新：导演模式双层（sticky/pending）+ 内置场景 + `/direct`；详见 CHANGELOG.md。

- 2026年8月16日，v2.2.9更新：润色输出通道（user 演唱指导 / assistant 标签实验）+ NL 监听器优先级拦截实验；详见 CHANGELOG.md。

- 2026年8月16日，v2.2.2更新：自然语言触发唱歌（正则快路径）、WebUI 唱歌通道、命令 @bot 后缀归一化；修复风格库静态标签被唱出（转 user 通道自然语言）、JSON 提示换行；详见 CHANGELOG.md。

- 2026年8月16日，v2.2.0更新：唱歌模式增强——风格库（JSON 配置）、`/sing -s/-p/(风格)` 参数、`/singstyle` 会话级风格组管理、歌词 LLM 润色（默认关）、Voice Studio 唱歌配置分区、统一 flag 解析器；详见 CHANGELOG.md。

- 2025年4月24日，初版发布，**TTS**基本功能可以使用。目前尚未测试**VoiceDesign**与**VoiceClone**功能。
- 2025年4月26日，v1.2.0更新：
  - 增加 **/ttsswitch**，支持在 **默认 / 设计 / 克隆** 三种输出模式之间切换；
  - 调整唱歌逻辑为仅允许 **/sing** 单次触发；
  - 完善 **VoiceDesign** 与 **VoiceClone** 的模型接入与配置说明；
  - 将 **VoiceClone** 参考音频目录约定收敛为插件根目录下的 **clone/** 文件夹，并同步更新命令帮助与错误提示；
  - 修正 **VoiceClone** 调用方式：不再错误请求不存在的 `/audio/voice/clone` 路由，而是在实际合成时按官方文档改用 `chat/completions + audio.voice(data URL)`；
  - 修正 **design** 模式的实际合成逻辑：切换到该模式后改为直接使用 `mimo-v2.5-tts-voicedesign`，并将音色描述文本放入 `user` 消息中参与合成；
  - 修正 **VoiceDesign** 请求参数，避免对 `mimo-v2.5-tts-voicedesign` 传入不支持的 `audio.voice`，也避免错误使用无效占位音色 ID；
  - 新增克隆音色的自然语言风格控制、音频标签控制；
  - 接口失败时可直接输出更具体的报错原因。
- 2025年4月26日，v1.2.1更新：
  - 修正 `api_base_url` 的兼容处理：现在即使误填为 `https://api.xiaomimimo.com` 或完整的 `.../v1/chat/completions`，插件也会自动归一化到正确的基础地址，避免拼接后出现 404；
  - 为 TTS / VoiceClone / VoiceDesign 请求增加更明确的运行日志，失败时会直接带出实际请求 URL 与模型名，便于确认是否命中新逻辑、是否仍在使用错误地址。
- v1.2.0、v1.2.1、v1.2.2 以及 v1.2.3 均使用GPT-5.4进行生成。
- 2025年4月26日，v1.2.2更新：
  - 新增用户设置持久化：插件重载、热更新后仍可保留每个用户自己的音色、模式、情感、语速、音高、输出格式等设置；
  - 自动 TTS 的装饰阶段优先级已前移，使文本清理类插件可优先处理结果，减少异常文本被直接朗读；
  - 增强提示词泄漏拦截，降低 persona / skill / reasoning / system prompt 等内部文本被自动 TTS 朗读的概率；
  - 自定义音色注册表迁移到 AstrBot `data` 目录，减少插件更新覆盖导致的注册信息丢失；
  - 对齐 AstrBot 大文件存储规范：VoiceClone 参考音频的推荐上传位置调整为 **`data/plugin_data/astrbot_plugin_mimo_tts/clone/`**，推荐命令写法为 `/voiceclone <ID> clone/文件名`。
- 2025年4月26日，v1.2.3更新：
  - 新增 `send_text_with_tts` 配置项，可控制自动 TTS 时是否同时保留文字输出；
  - 新增 `/tts_off` 与 `/tts_on`，用于按当前对话关闭/恢复自动 TTS；
  - 新增 `/text <on|off>`，用于按当前对话覆盖自动 TTS 的文字同步开关；
  - 新增 `/mimo_say <文本>` 作为即时合成命令入口，并移除旧 `/tts <文本>`；
  - `ttsconfig` 现会显示当前对话的自动 TTS 开关状态。
- 2026年4月28日更新：
  - 新增路径白名单安全机制，防止目录穿越攻击；
  - 新增 `on_unload()` 资源释放钩子；
  - 修复配置引用脱钩、磁盘清理路径异常等问题；
  - 消除情感检测逻辑重复，优化代码结构；
  - 今日更新使用 mimo-v2.5 对代码和功能进行优化。
- 2026年4月30日更新：
   - 唱歌模式 `/sing` 改为单次触发模式，执行后自动恢复原始设置，避免持续污染普通 TTS；
   - `/sing` 新增 `-音色名` 参数支持，可临时指定唱歌音色（如 `/sing -冰糖 歌词`）；
   - 新增 `sing_voice` 插件配置项，支持通过下拉选择框配置唱歌模式默认音色；
   - 唱歌音色优先级：命令参数 > 当前用户音色 > 插件配置 `sing_voice`；
   - `main.py` 中 9 个命令处理器（`/text`、`/sing`、`/voice`、`/ttsswitch`、`/preset`、`/voiceclone`、`/voicegen`、`/ttsconfig`、`/ttsraw`）统一改用 `self._parse_cmd()` 提取参数，减少重复的字符串处理代码；
   - `main.py` 用户状态持久化：将过期用户淘汰逻辑 `_evict_stale_users()` 移入写锁内，确保淘汰与持久化的原子性，避免并发写入时的竞态条件；
   - `tts/mimo_provider.py` 新增不可重试 HTTP 状态码处理：遇到 400（参数错误）、401（未授权）、403（鉴权失败）时立即终止重试，减少无意义的重试等待；
   - `voice/voice_manager.py` 收窄 `_backup_corrupted_file()` 的异常捕获范围，由 `except Exception` 改为 `except (OSError, shutil.Error)`，避免意外吞掉非文件系统相关异常；
   - 使用 mimo-v2.5-pro 生成。
- 2026年5月12日，v1.3.0更新：
   - 将 28 个命令处理器从 `main.py` 拆分至 `handlers/` 子模块，`main.py` 仅保留类结构与委托调用；
   - 默认音频输出格式从 `mp3` 改为 `wav`；
   - 删除空模块 `core/compat.py`；
   - 清理 `core/constants.py` 中未被引用的孤立常量。
- 2026年5月26日，v1.4.0更新：
   - 新增文本分段 TTS：支持 4 种分段规则，长文本自动切分为多段独立发送，首段短文字快速回复、后续段落语音补充；
   - 新增分段语音输出概率（0.0~1.0 滑块）与分段数量上限；
   - 新增 LLM 音色润色：调用 LLM 为文本注入 MiMO 音频标签，增强语音表现力，支持自定义 Provider 与提示词；
   - 润色延后至确认发语音时才执行，节省 token；
   - 分段模式兼容 outputpro 等输出增强插件；
   - 默认音色改为下拉选项（9 种内置音色），默认语速/音高/触发概率增加滑块控件；
   - `main.py` 进一步拆分：提取 `core/text_utils.py`、`core/user_state.py`、`tts/synthesis.py`，从 1281 行降至 529 行；
    - 提升最低版本要求至 AstrBot v4.5.7。
- 2026年5月28日，v2.0.0更新：
    - 新增 Voice Studio WebUI 插件页面：内置可视化管理界面，包含语音合成、音色管理、插件配置、会话管理、关于五个分页；
    - 会话管理：支持查看完整 UMO、按 UID/UMO 搜索、会话总数统计、编辑/重置/删除会话配置；
    - 会话编辑支持独立配置分段与润色开关，首次创建时自动继承全局配置；
    - 合成页新增 LLM 润色开关（页面局部，不写回全局配置）；
    - `/voicegen` 支持已注册音色 ID 直接切换，自动切换输出模式为设计；
    - WebUI 安全加固：voice_id 输入过滤、base64 大小限制、配置/会话 key 白名单、文本长度截断；
    - 内联 SVG 图标系统，零 CDN 依赖；
    - Sidebar Island 模块化设计，入场动画、卡片光晕、响应式布局。
- 2026年5月30日，v2.1.0更新：
    - 配置面板重构为嵌套分类（API 设置、音色设置、TTS 参数、输出设置、文本分段、语音润色、声音克隆、声音设计、预设描述、高级设置）；
    - 高级设置新增模型超参：采样温度（temperature）、核采样阈值（top_p），透传至 MiMO API；
    - 新增插件日志系统（WebUI）：文件日志、JSON 格式、7 天滚动清理、级别过滤，不影响 AstrBot 内置日志；
    - 命令权限控制：25 个管理指令限制为管理员使用（`/mimo_say`、`/sing`、`/ttsinfo` 公开）；
    - 新增命令总览表格；
    - temp 文件清理上限从 500MB 降至 100MB；
    - WebUI 启动优化：Vue/Vue Router 改为本地文件，消除 CDN 延迟；
    - WebUI 通知改为 toast 样式（右上角滑入，3s 自动消失）；
    - 通过 i18n 覆盖插件页面描述（替换默认的 Plugin Page entry）。
-  2026-07-13 v2.1.1更新（感谢来自 @ LilycleHeart 的大佬提供的更新）：
    - 新增：
    - 文字异步发送：新增全局配置 `send_text_async`（默认关闭）。开启且同时保留文字输出时，文字立即发出，润色 + TTS 在后台合成完成后追加语音，降低首条回复等待；
    - 会话级覆盖：每会话可独立设置 `text_async`（`null` 继承全局）；WebUI 会话详情/编辑页同步增加开关与状态展示；
    - 插件侧边栏图标：`metadata.yaml` 增加 `icon: mdi-account-voice`。
    - 优化：
    - Voice Studio 主题改为跟随 AstrBot Dashboard：通过 `bridge.onContext()` 监听 `isDark`，移除独立主题切换按钮；页脚改为只读主题状态指示；
    - 侧边栏 CSS 简化并提高优先级：去掉 `@property`、复杂光晕/`!important` 堆叠，固定宽度 240px，保证在 Dashboard 中基础布局稳定。

    - 修复：修复部分 WebView 不支持 `@property` 导致 sidebar 样式解析失败、被 Dashboard 基础样式覆盖的问题。
- 2026-08-16 v2.1.4更新：
    - 修复 `/mimo_say` 与 WebUI 合成接口的参数覆盖未进入控制提示词的问题（`build_prompt` 此前重读持久化设置而非合并后的覆盖副本）：`-speed` / `-pitch` / `-breath` / `-stress` / `-dialect` / `-volume` 与具名情感（如 `-emotion happy`）此前静默失效，现恢复生效；`-emotion off` 现可正确关闭情感。曾设置过这些参数的用户升级后可能感觉语音风格"恢复生效"，属预期行为；
    - 同时加固：`auto` / `off` 等控制值不再以字面形式（如"用auto的语气"）混入控制提示词；
    - 修复 design / clone 输出模式下 `/sing` 走错模型导致合成失败的问题：唱歌强制回退 `mimo-v2.5-tts` + 预置音色（当前音色为自定义克隆/设计音色时，自动按 `sing_voice` → `default_voice` → `mimo_default` 顺序兜底）；
    - `apply_singing_tag` 兼容官方"多风格同括号"写法（如 `(唱歌 温柔)`、`（唱歌，欢快）`），不再产生双重 `(唱歌)` 前缀。
    - 命名矫正：`build_system_prompt` → `build_control_prompt`、`synthesize(system_prompt=)` → `control_prompt=`。两者实际均为 MiMO 官方要求的 **user 角色控制指令**，原命名易被误读为 system prompt（纯内部重命名，零行为变化）。
    - `/sing` 开头风格括号语法：`/sing (温柔) <歌词>`（也支持 `(温柔 甜美)` 多词、`(唱歌)(温柔)词` 混排）。括号内的风格词自动移入 user 角色控制指令，assistant 只保留精确 `(唱歌)` 标签——此前 `(温柔)` 会被当作歌词读出来。带守卫：括号内容含句读或任一词超过 8 字时视为歌词原文保留，不误吞。
- `v2.2.0` 之后仅在此列主要版本摘要；逐项修复与完整条目请以 `CHANGELOG.md` 为准。

## 作者的怪想法

经过测试，在多次使用**voiceclone**以及**voicedesign**连续生成TTS后，可能会产生不一样的声音。可以等待几分钟或更改提示词后继续生成，基本上可以正常使用，该问题在*MiMO Studio*试用时也出现过。

若开启笑声模式，部分情况下在使用**voiceclone**模式时，可能会出现长句子出现语句间有杂音的问题。

**/sing**目前还是会有较短句出现效果不合预期的情况，可能需要参考`/sing`指令的操作，对输出的唱歌音色进行控制。

4月30日更：唱歌模式我也力竭了，还特地上了兜底机制，让输出音色（至少？）可被控制，最后我还是推荐**中文环境下**指定使用**茉莉**作为唱歌音色，我认为是声调相对最舒服的那一档。

5月26日更新：吹水时看到有群u有tts分段回复的想法，所以就加入了 `分段输出` 的功能。虽然这一版发布其实有一点点问题，就是首段话的转换概率极低和不能一点点的拆分，不过还是尽力让插件有点效果，后续我尝试有没有其他方案给我一点思路（


5月28日更：先前制作的[voice_studio_webUI](https://github.com/SteveBaka/voice_studio_webUI)最后还是决定并入插件中，主要还是为了简化上传**voiceclone**所需要的音频文件的操作；并且使用新支持的 `plugin-page` 功能，这样解决了需要暴露端口的问题，并且还可以快速预览语音的合成效果，美滋滋）

8月16日更新：不是，有段时间没用了，这tts怎么还是这个样啊，V3呢，救一救啊，急急急（

> 笑话1:使用*voiceclone*不要学习作者在测试时，上传并使用非官方支持的*中文/English*以外的语言，效果自测（就是很奇怪罢了）。「被mimo-v2.5-pro重构了一次插件，没想到效果变好了很多，这对吗？」

> 笑话2：`mimo-v2.5`怎么这么喜欢`https://open.bigmodel.cn/api/paas/v4`，我真的每次改写都能看到这个问题，包括新生的webUI插件也是如此，红温了

> 笑话3: `分段输出` 会加大蚊子音的出现概率，所以不建议开启 *comma* 分段，而且我也没招了（

> 笑话4: 不得不说让 `mimo-v2.5-pro` 独立设计前端还是有点一般，甚至让 `longcat-v2-preview` 协助了一手，才接近 `voice_studio_webUI` 的设计（

## 致谢

本项目的诞生离不开各个项目的支持，在此表示由衷的感谢。

- **[Xiaomi MiMo](https://platform.xiaomimimo.com/)** — MiMO-V2.5-TTS 模型提供方，本项目的 TTS 核心能力基于该模型实现
- **[AstrBot](https://github.com/Soulter/AstrBot)** — 多平台智能对话机器人框架，本项目的核心模块源自 AstrBot 插件生态
- **[astrbot_plugin_tts_emotion_router](https://github.com/muyouzhi6/astrbot_plugin_tts_emotion_router)** — 来自 [muyouzhi6](https://github.com/muyouzhi6) 大佬开发的 AstrBot TTS 情绪路由插件，本项目的初步实现方式参考自这个插件


## License

MIT