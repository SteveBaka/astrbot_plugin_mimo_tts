export const EMOTIONS = [
  'happy', 'sad', 'angry', 'neutral', 'whisper', 'surprised', 'excited',
  'gentle', 'serious', 'romantic', 'fearful', 'disgusted', 'sarcastic',
  'nostalgic', 'playful', 'calm', 'anxious', 'proud', 'tender', 'lazy'
];

export const EMOTION_OPTIONS = [
  { value: 'happy', label: '开心 (happy)' },
  { value: 'gentle', label: '温柔 (gentle)' },
  { value: 'excited', label: '兴奋 (excited)' },
  { value: 'playful', label: '俏皮 (playful)' },
  { value: 'tender', label: '柔情 (tender)' },
  { value: 'romantic', label: '浪漫 (romantic)' },
  { value: 'calm', label: '平静 (calm)' },
  { value: 'neutral', label: '中性 (neutral)' },
  { value: 'whisper', label: '耳语 (whisper)' },
  { value: 'lazy', label: '慵懒 (lazy)' },
  { value: 'nostalgic', label: '怀旧 (nostalgic)' },
  { value: 'sad', label: '悲伤 (sad)' },
  { value: 'anxious', label: '焦虑 (anxious)' },
  { value: 'fearful', label: '恐惧 (fearful)' },
  { value: 'serious', label: '严肃 (serious)' },
  { value: 'proud', label: '骄傲 (proud)' },
  { value: 'surprised', label: '惊喜 (surprised)' },
  { value: 'angry', label: '愤怒 (angry)' },
  { value: 'sarcastic', label: '讽刺 (sarcastic)' },
  { value: 'disgusted', label: '厌恶 (disgusted)' }
];

export const BUILTIN_VOICES = [
  { id: 'mimo_default', name: 'MiMo-默认', label: 'mimo_default（默认）' },
  { id: '冰糖', name: '冰糖', label: '冰糖（女 · 中文）' },
  { id: '茉莉', name: '茉莉', label: '茉莉（女 · 中文）' },
  { id: '苏打', name: '苏打', label: '苏打（男 · 中文）' },
  { id: '白桦', name: '白桦', label: '白桦（男 · 中文）' },
  { id: 'Mia', name: 'Mia', label: 'Mia（女 · 英文）' },
  { id: 'Chloe', name: 'Chloe', label: 'Chloe（女 · 英文）' },
  { id: 'Milo', name: 'Milo', label: 'Milo（男 · 英文）' },
  { id: 'Dean', name: 'Dean', label: 'Dean（男 · 英文）' }
];

export const FORMATS = ['wav', 'mp3', 'ogg'];

export const PRESETS = [
  {
    name: 'default',
    label: '标准均衡',
    desc: '自然对话基准',
    emotion: 'neutral',
    speed: 1.0,
    pitch: 0,
    breath: false,
    stress: false,
    voice: 'mimo_default',
    style_hint: '清晰自然的日常对话语调，节奏舒展平稳'
  },
  {
    name: 'gentle_female',
    label: '温柔女生',
    desc: '清甜气感轻语',
    emotion: 'gentle',
    speed: 0.95,
    pitch: 2,
    breath: true,
    stress: false,
    voice: '冰糖',
    style_hint: '像午后阳光下的轻声细语，声线柔软清甜，尾音柔和'
  },
  {
    name: 'energetic',
    label: '元气活力',
    desc: '轻快明亮有弹性',
    emotion: 'excited',
    speed: 1.2,
    pitch: 1,
    breath: false,
    stress: true,
    voice: '茉莉',
    style_hint: '像清晨第一缕阳光般轻快雀跃，语气明朗有弹性'
  },
  {
    name: 'news_anchor',
    label: '专业播报',
    desc: '稳重利落端庄',
    emotion: 'serious',
    speed: 1.05,
    pitch: 0,
    breath: false,
    stress: true,
    voice: '苏打',
    style_hint: '吐字清晰饱满，节奏干脆利落，稳重端庄的播音腔'
  },
  {
    name: 'bedtime_story',
    label: '深夜故事',
    desc: '低速舒缓哄睡感',
    emotion: 'gentle',
    speed: 0.85,
    pitch: 1,
    breath: true,
    stress: false,
    voice: '茉莉',
    style_hint: '像深夜电台故事主播，语速放缓舒缓，气声轻柔有画面感'
  },
  {
    name: 'sad_comfort',
    label: '温柔安慰',
    desc: '温暖共情轻声抚慰',
    emotion: 'tender',
    speed: 0.9,
    pitch: -1,
    breath: true,
    stress: false,
    voice: '白桦',
    style_hint: '放低音量轻轻安抚，声线带着温暖包容的共情与停顿'
  },
  {
    name: 'dramatic',
    label: '戏剧张力',
    desc: '强重音情绪饱满',
    emotion: 'angry',
    speed: 1.1,
    pitch: 2,
    breath: false,
    stress: true,
    voice: 'Dean',
    style_hint: '情绪浓烈饱满，重音突出、抑扬顿挫，富有舞台表现力'
  },
  {
    name: 'whisper_secret',
    label: '耳边低语',
    desc: '贴近气声私语',
    emotion: 'whisper',
    speed: 0.8,
    pitch: -2,
    breath: true,
    stress: false,
    voice: 'Chloe',
    style_hint: '贴近耳畔的气声私语，气息轻盈绵密，语速轻缓'
  }
];

export const CONFIG_TABS = [
  {
    id: 'basic',
    code: '01',
    label: '连接与基础',
    ic: 'settings',
    subtitle: 'API 鉴权、模型通道、兜底音色与底层运行参数',
    sections: [
      {
        title: 'API 与模型',
        ic: 'settings',
        fields: [
          { key: 'api_key', label: 'MiMO API Key', type: 'password', hint: '从 MiMO 开放平台获取', fullWidth: true },
          { key: 'api_base_url', label: 'API Base URL', type: 'text', hint: '默认 https://api.xiaomimimo.com/v1（需包含 /v1；支持中转端点）', fullWidth: true },
          { key: 'model', label: '默认模型', type: 'text', hint: '当前仅支持 mimo-v2.5-tts' },
          { key: 'clone_model', label: '克隆模型', type: 'text', hint: '当前仅支持 mimo-v2.5-tts-voiceclone' },
          { key: 'design_model', label: '设计模型', type: 'text', hint: '当前仅支持 mimo-v2.5-tts-voicedesign' }
        ]
      },
      {
        title: '基础音色与底层参数',
        ic: 'tool',
        desc: '此处设置未绑定风格档案时的全局兜底音色与底层网络采样参数；风格档案请在 Voice Studio 音色页管理。',
        linkTo: '/voices',
        linkText: '前往音色与风格档案 →',
        fields: [
          {
            key: 'default_voice',
            label: '默认音色',
            type: 'select',
            options: ['mimo_default', '冰糖', '茉莉', '苏打', '白桦', 'Mia', 'Chloe', 'Milo', 'Dean'],
            hint: 'default 模式兜底预置音色；自定义音色与风格档案请在 Voice Studio 音色页配置'
          },
          {
            key: 'tts_output_mode',
            label: 'TTS 输出模式',
            type: 'select',
            options: ['default', 'design', 'clone'],
            hint: 'default=预置 / design=文字设计 / clone=音频复刻；全局兜底，会话可用 /ttsswitch 切换；自定义音色与风格档案在 Voice Studio 音色页配置'
          },
          {
            key: 'temperature',
            label: '采样温度（temperature）',
            type: 'slider',
            min: 0,
            max: 1.5,
            step: 0.1,
            hint: '较低更稳，较高更随机；TTS 推荐 0.6'
          },
          {
            key: 'top_p',
            label: '核采样阈值（top_p）',
            type: 'slider',
            min: 0.01,
            max: 1.0,
            step: 0.01,
            hint: '控制生成多样性，推荐 0.95'
          },
          { key: 'timeout', label: 'API 超时（秒）', type: 'number', hint: '单次 HTTP 请求超时；改后建议重载插件' },
          { key: 'max_retries', label: '失败重试次数', type: 'number', hint: '请求异常时的自动重试上限；改后建议重载插件' }
        ]
      }
    ]
  },
  {
    id: 'output',
    code: '02',
    label: '出音与分段',
    ic: 'adjustments',
    subtitle: '自动出音触发、流式/异步投递、声音微调与文本分段',
    sections: [
      {
        title: '自动出音与流式',
        ic: 'adjustments',
        fields: [
          { key: 'auto_tts', label: '自动 TTS', type: 'bool', hint: '拦截 LLM 回复自动生成语音；会话内可用 /ttsoff /ttson 临时开关' },
          {
            key: 'audio_format',
            label: '音频格式',
            type: 'select',
            options: ['wav', 'mp3', 'ogg'],
            hint: '推荐使用 wav（无转码损耗，兼容性最好）'
          },
          {
            key: 'adaptive_triggers',
            label: '出音来源（可多选）',
            type: 'multi',
            fullWidth: true,
            options: [
              { value: 'voice_input', label: '语音输入（用户发语音→本条回复强制出音）' },
              { value: 'nl_voice', label: '自然语言朗读（「用语音说/朗读/念…」→ 直接合成，不进 LLM）' },
              { value: 'dice', label: '触发概率掷骰（自动配音）' }
            ],
            hint: '可多选，彼此 OR 共存；勾选掷骰后由「自动配音触发概率」决定是否出音'
          },
          {
            key: 'probability',
            label: '自动配音触发概率',
            type: 'slider',
            min: 0,
            max: 1,
            step: 0.1,
            fullWidth: true,
            hint: '勾选「触发概率掷骰」后生效：0=不触发，1=每次都触发；会与「分段语音概率」相乘'
          },
          {
            key: 'stream_llm_tts_compat',
            label: '流式输出自动 TTS 兼容',
            type: 'bool',
            fullWidth: true,
            hint: 'AstrBot 开启流式输出时仍自动补音（全文一条音）；与「文本分段」二选一'
          },
          {
            key: 'tts_stream_synthesis',
            label: 'MiMO TTS API 流式合成（实验）',
            type: 'bool',
            hint: '仅 default 模型非唱歌请求 stream=true；clone/design 恒非流式，失败自动降级'
          },
          { key: 'stream_tts_timeout', label: '流式合成超时（秒）', type: 'number', hint: 'API 流式合成总超时，超时降级非流式（最小 5）' },
          { key: 'send_text_with_tts', label: 'TTS 同步发送文字', type: 'bool', hint: '开启时保留原文本并附加语音；关闭尽量只发语音；会话内可用 /text on|off 切换' },
          {
            key: 'send_text_async',
            label: '文字异步发送',
            type: 'bool',
            hint: '非流式下文字先行、语音后台追加；流式输出时由平台直播文字'
          },
          { key: 'min_text_length', label: '最小文本长度', type: 'number', hint: '低于此字数不触发自动 TTS' },
          { key: 'max_text_length', label: '最大文本长度', type: 'number', hint: '超过此字数截断（MiMO 单次上限约 5000）' }
        ]
      },
      {
        title: '声音微调与文本分段',
        ic: 'scissors',
        fields: [
          { key: 'default_speed', label: '默认语速', type: 'slider', min: 0.5, max: 2.0, step: 0.1, hint: '0.5~2.0，1.0 为正常语速' },
          { key: 'default_pitch', label: '默认音高', type: 'slider', min: -12, max: 12, step: 1, hint: '-12~+12 半音，0 为原始音高' },
          { key: 'style_hint', label: '全局风格提示', type: 'text', hint: '如：温柔甜美（嵌入 prompt 控制声音风格）' },
          { key: 'emotion_override', label: '默认情感覆盖', type: 'text', hint: '留空=自动检测；可填 happy/sad/angry/whisper 等' },
          {
            key: 'tts_example_inject',
            label: '普通 TTS 风格示例注入',
            type: 'bool',
            hint: '开启后按情感匹配风格示例池并入 user 控制通道（默认关）',
            fullWidth: true
          },
          { key: 'breath_enabled', label: '呼吸声', type: 'bool', hint: '加入自然换气声增强真实感' },
          { key: 'stress_enabled', label: '重音模式', type: 'bool', hint: '强调重音节奏，适合播音朗读' },
          { key: 'laughter_enabled', label: '笑声', type: 'bool', hint: '允许自然笑声融入语音' },
          { key: 'pause_enabled', label: '停顿模式', type: 'bool', hint: '增加句间停顿，适合情感朗读' },
          {
            key: 'enable_segmentation',
            label: '启用文本分段',
            type: 'bool',
            hint: '长文本段字+段音逐段投递（仅非流式生效；与「流式兼容」二选一）'
          },
          {
            key: 'segment_pattern',
            label: '分段规则',
            type: 'select',
            options: ['sentence', 'paragraph', 'comma', 'mixed'],
            hint: 'sentence=句末标点，paragraph=空行，comma=逗号分号，mixed=混合'
          },
          { key: 'segment_max_count', label: '分段数量上限', type: 'number', hint: '超过此数量的分段将合并；0=不限制' },
          {
            key: 'segment_text_fallback',
            label: '无语音段落文字兜底',
            type: 'bool',
            hint: '未命中或合成失败的段落以纯文本发出，避免内容丢失；关闭后未命中段落将被丢弃'
          },
          {
            key: 'segment_voice_probability',
            label: '分段语音概率',
            type: 'slider',
            min: 0,
            max: 1,
            step: 0.1,
            fullWidth: true,
            hint: '全局触发通过后每段独立掷骰；1.0=全语音，0.0=全文字'
          }
        ]
      }
    ]
  },
  {
    id: 'polish',
    code: '03',
    label: '润色与人格',
    ic: 'sparkles',
    subtitle: 'LLM 音频标签润色、官方智能润色与人格助手编译配置',
    sections: [
      {
        title: '语音润色（LLM）',
        ic: 'sparkles',
        fields: [
          { key: 'enable_voice_polish', label: '启用 LLM 润色', type: 'bool', hint: 'TTS 前调用 LLM 注入 MiMO 音频标签，提升表现力' },
          { key: 'display_polished_text', label: '展示文字用润色后文本', type: 'bool', hint: '展示文字与语音内容一致，需等待一次润色 LLM 调用' },
          {
            key: 'polish_llm_provider',
            label: '润色 LLM Provider',
            type: 'provider',
            emptyLabel: '跟随当前对话模型',
            hint: '留空使用当前对话模型；建议选择轻量快速模型以减少 TTS 首字延迟'
          },
          {
            key: 'polish_timeout',
            label: '润色 LLM 超时（秒）',
            type: 'number',
            hint: '超过该秒数直接降级原文合成，避免慢模型卡住语音；0=不限制'
          },
          {
            key: 'optimize_text_preview',
            label: '官方智能润色（optimize_text_preview）',
            type: 'bool',
            hint: 'voicedesign 官方服务端参数（仅设计模式生效），与上方 LLM 润色建议二选一',
            fullWidth: true
          },
          {
            key: 'polish_prompt',
            label: '润色提示词',
            type: 'textarea',
            fullWidth: true,
            collapsible: true,
            rows: 7,
            hint: '{text} 为原文占位符；留空使用内置模板'
          }
        ]
      },
      {
        title: '人格助手与风格档案',
        ic: 'planet',
        profileSummaryCard: true,
        desc: '风格档案的创建、编辑、试听与删除统一在 Voice Studio「音色与风格档案」页进行；此处仅配置人格编译开关与所用 LLM。',
        linkTo: '/voices',
        linkText: '前往管理风格档案 →',
        fields: [
          {
            key: 'persona_enabled',
            label: '启用人格助手',
            type: 'bool',
            hint: '在 Voice Studio 弹窗中用 AstrBot 人格 prompt 一键生成草稿与 AI 优化；运行时不读人格',
            fullWidth: true
          },
          {
            key: 'persona_llm_provider',
            label: '生成 / 优化用 LLM Provider',
            type: 'provider',
            emptyLabel: '跟随 AstrBot 默认对话模型',
            hint: '人格生成、AI 风格优化与场景 AI 生成默认模型；留空用 AstrBot 默认对话模型；音色页弹窗内可临时切换'
          },
          {
            key: 'persona_compile_timeout',
            label: '人格编译超时（秒）',
            type: 'number',
            hint: '0=不限制；按钮触发的一次性动作（人格编译 / AI 生成场景），建议 15 秒以内'
          }
        ]
      }
    ]
  },
  {
    id: 'sing',
    code: '04',
    label: '唱歌演绎',
    ic: 'microphone',
    subtitle: '自然语言点唱、歌词标签润色与唱歌风格库',
    sections: [
      {
        title: '触发与润色策略',
        ic: 'microphone',
        fields: [
          { key: 'nl_sing_enabled', label: '自然语言触发唱歌', type: 'bool', hint: '匹配「用X的声线唱<歌词>」/「唱<歌词>」句式时直接演唱（正则快路径，零 LLM 依赖）' },
          { key: 'nl_sing_tool', label: 'NL 唱歌 LLM 工具兜底', type: 'bool', hint: '自由措辞交由 LLM 工具解析演唱（需同时开启自然语言触发）' },
          { key: 'nl_sing_cooldown', label: 'NL 唱歌冷却（秒）', type: 'number', hint: '同一对话两次触发的最小间隔，防刷屏；0=不限制' },
          { key: 'sing_lyrics_polish', label: '歌词 LLM 润色', type: 'bool', hint: '唱歌前调用 LLM 生成 60 字内画面感演唱指导并并入 user 风格通道（非音频标签）；关闭时零影响' },
          {
            key: 'sing_polish_llm_provider',
            label: '唱歌润色 Provider',
            type: 'provider',
            emptyLabel: '回退润色 Provider → 当前对话模型',
            hint: '留空依次回退「润色 LLM Provider」与当前对话模型；建议轻量模型'
          },
          {
            key: 'sing_style_source',
            label: '风格注入源',
            type: 'select',
            options: ['prompt', 'tag', 'off'],
            hint: 'prompt=user 自然语言描述（推荐）；tag=仅收集风格词；off=仅 (唱歌)'
          },
          { key: 'sing_polish_timeout', label: '润色 LLM 超时（秒）', type: 'number', hint: '超时直接放弃润色开唱，避免卡住等待；0=不限制' },
          { key: 'sing_polish_cache_ttl', label: '润色结果缓存（秒）', type: 'number', hint: '同歌词+同风格有效期内复用上次润色，重复唱零延迟；0=关闭' }
        ]
      },
      {
        title: '提示词与唱歌风格库',
        ic: 'list',
        fields: [
          {
            key: 'sing_tag_prompt',
            label: '风格标签筛选提示词',
            type: 'textarea',
            fullWidth: true,
            collapsible: true,
            rows: 7,
            hint: '{style} 风格描述占位符、{text} 歌词占位符；输出经官方词表白名单过滤'
          },
          {
            key: 'sing_direct_prompt',
            label: '演唱指导提示词（user 通道）',
            type: 'textarea',
            fullWidth: true,
            collapsible: true,
            rows: 7,
            hint: 'user 通道：LLM 输出 60 字内画面感演唱描述。支持 {text}/{style} 占位符'
          },
          {
            key: 'sing_styles',
            label: '唱歌风格库（JSON）',
            type: 'json',
            fullWidth: true,
            rows: 11,
            hint: 'JSON 数组，最外层必须有 [ ]；每项含 name / style / tags / style_tags / voice / speed / pitch（后五项可省）'
          }
        ]
      }
    ]
  },
  {
    id: 'creative',
    code: '05',
    label: '创作型语音',
    ic: 'sparkles',
    subtitle: 'mimo_story_tts 创作正文生成、篇幅控制与语气直出',
    sections: [
      {
        title: '创作型语音（mimo_story_tts）',
        ic: 'sparkles',
        fields: [
          {
            key: 'creative_enabled',
            label: '启用创作型语音（mimo_story_tts）',
            type: 'bool',
            hint: '开启后需在 AstrBot 工具面板启用 mimo_story_tts；创作请求由 LLM 生成正文并朗读'
          },
          {
            key: 'creative_inline_tags',
            label: '创作直出语气标签',
            type: 'bool',
            hint: '开启后创作直接输出 (风格) 与 [音频标签]，跳过二次润色省一次延迟（推荐）'
          },
          {
            key: 'creative_llm_provider',
            label: '创作 LLM Provider',
            type: 'provider',
            emptyLabel: '跟随当前会话对话模型',
            hint: '留空使用当前会话的对话模型；生成正文会写入对话历史'
          },
          { key: 'creative_max_chars', label: '创作正文长度上限（字）', type: 'number', hint: '允许 50~2000；超出上限时尽量按句末截断且不切断音频标签' },
          { key: 'creative_cooldown', label: '创作语音冷却（秒）', type: 'number', hint: '同一会话两次触发的最小间隔，防刷屏；0=不限制' },
          { key: 'creative_timeout', label: '创作 LLM 超时（秒）', type: 'number', hint: '超时放弃本次创作与语音；0=不限制' },
          {
            key: 'creative_prompt',
            label: '创作提示词模板',
            type: 'textarea',
            fullWidth: true,
            rows: 6,
            hint: '{brief}=用户创作要求、{length}=篇幅说明；留空用内置模板'
          }
        ]
      }
    ]
  },
  {
    id: 'director',
    code: '06',
    label: '导演与角色',
    ic: 'palette',
    subtitle: '/direct 场景导演、角色绑定策略与角色库 JSON',
    sections: [
      {
        title: '导演模式与自由解析',
        ic: 'sparkles',
        fields: [
          { key: 'director_enabled', label: '启用导演模式', type: 'bool', hint: '总开关：/direct + 合成页控制台；注入 default/clone/sing 的 user 控制通道（design 不注入）' },
          { key: 'director_characters_enabled', label: '启用角色库', type: 'bool', hint: '开启后可用 /direct <角色名> 或控制台角色下拉；在下方「角色库定义」JSON 中维护条目，保存即生效' },
          {
            key: 'director_parse_llm',
            label: 'LLM 自由解析',
            type: 'bool',
            hint: '内置场景/角色/场景档案/三维稿未命中时，用 LLM 把自然语言整理成导演场景（需先启用导演模式）'
          },
          {
            key: 'character_voice_policy',
            label: '角色音色策略',
            type: 'select',
            options: ['keep', 'force'],
            hint: 'keep=已自定义音色不覆盖；force=应用角色时总是切换音色'
          },
          {
            key: 'character_mode_policy',
            label: '角色输出模式策略',
            type: 'select',
            options: ['keep', 'bind'],
            hint: 'keep=不改会话输出模式；bind=角色含 tts_mode（default/clone）时切换；design 不绑定'
          },
          {
            key: 'director_parse_llm_provider',
            label: '导演解析 Provider',
            type: 'provider',
            emptyLabel: '回退润色 Provider → 当前对话模型',
            hint: '留空依次回退「润色 LLM Provider」与当前对话模型'
          },
          { key: 'director_timeout', label: '导演解析超时（秒）', type: 'number', hint: '0=不限制；超时降级为无法识别' },
          { key: 'director_cache_ttl', label: '导演解析缓存（秒）', type: 'number', hint: '同描述命中缓存避免重复 LLM；0=关闭', fullWidth: true },
          {
            key: 'director_parse_prompt',
            label: '导演解析提示词',
            type: 'textarea',
            fullWidth: true,
            collapsible: true,
            rows: 6,
            hint: '{text} 为用户描述占位符；留空用内置模板'
          }
        ]
      },
      {
        title: '导演角色库（JSON）',
        ic: 'user-circle',
        fields: [
          {
            key: 'director_characters',
            label: '角色库定义',
            type: 'json',
            fullWidth: true,
            rows: 13,
            hint: 'JSON 数组，最外层必须有 [ ]。每项含 id / name / character / baseline_guidance / scene / voice / style_words / tts_mode / enabled / note（可省）；旧角色可在音色页导入为风格档案'
          }
        ]
      }
    ]
  }
];

export const CONFIG_SECTIONS = CONFIG_TABS.flatMap(t => t.sections);

export function modeLabel(mode) {
  return ({ default: '默认', clone: '克隆', design: '设计', sing: '唱歌' })[mode] || mode;
}

export function modeBadgeClass(mode) {
  return ({ default: 'default', clone: 'clone', design: 'design', sing: 'sing' })[mode] || 'default';
}

export function profileCardBadges(p) {
  if (!p) return ['default'];
  if (Array.isArray(p.modes) && p.modes.length) return p.modes;
  const inferred = [];
  if ((p.clone_audio_path || '').trim() || (p.clone_style_prompt || '').trim()) inferred.push('clone');
  if ((p.design_description || '').trim()) inferred.push('design');
  if ((p.sing_style || '').trim()) inferred.push('sing');
  if (!inferred.length || (p.voice || '').trim() || (p.style_hint || '').trim()) inferred.unshift('default');
  return inferred;
}

export function profileSummaryText(p) {
  if (!p) return '（未填风格，回退全局）';
  return (
    (p.style_hint || '').trim()
    || (p.design_description || '').trim()
    || (p.clone_style_prompt || '').trim()
    || (p.sing_style || '').trim()
    || '（未填风格，回退全局）'
  );
}

export function profileSourceChip(p) {
  if (!p) return '未绑定人格';
  if ((p.source_persona_id || '').trim()) return `源自人格：${p.source_persona_id.trim()}`;
  if ((p.clone_audio_filename || '').trim()) return p.clone_audio_filename.trim();
  if ((p.sing_style || '').trim()) return '唱歌档案';
  if ((p.voice || '').trim()) return `预置：${p.voice.trim()}`;
  return '未绑定人格';
}

export function detectEmotionClient(text) {
  const t = String(text || '').toLowerCase();
  if (/开心|高兴|快乐|happy|哈哈|笑/.test(t)) return 'happy';
  if (/伤心|难过|悲伤|sad|哭|泪/.test(t)) return 'sad';
  if (/生气|愤怒|angry|怒/.test(t)) return 'angry';
  if (/低语|whisper|悄悄|耳语/.test(t)) return 'whisper';
  if (/惊喜|惊讶|surprised|wow|天/.test(t)) return 'surprised';
  if (/兴奋|excited|太棒|耶/.test(t)) return 'excited';
  if (/温柔|gentle|轻声/.test(t)) return 'gentle';
  if (/严肃|serious|认真/.test(t)) return 'serious';
  if (/浪漫|romantic|爱/.test(t)) return 'romantic';
  if (/恐惧|害怕|fearful|怕/.test(t)) return 'fearful';
  if (/厌恶|disgusted|恶心/.test(t)) return 'disgusted';
  if (/讽刺|sarcastic/.test(t)) return 'sarcastic';
  if (/怀旧|nostalgic|回忆/.test(t)) return 'nostalgic';
  if (/俏皮|playful|调皮/.test(t)) return 'playful';
  if (/平静|calm|安静/.test(t)) return 'calm';
  if (/焦虑|anxious|紧张/.test(t)) return 'anxious';
  if (/骄傲|proud|自豪/.test(t)) return 'proud';
  if (/柔情|tender/.test(t)) return 'tender';
  if (/慵懒|lazy|懒/.test(t)) return 'lazy';
  return 'neutral';
}
