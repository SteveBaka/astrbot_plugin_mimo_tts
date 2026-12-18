# -*- coding: utf-8 -*-
"""Voice Studio WebUI 的 REST API 包入口。

各业务域拆分在同目录的 *_api.py；本模块只做导出与路由注册。
"""

from __future__ import annotations

from functools import partial

from .config_api import (
    api_get_config,
    api_get_constants,
    api_health,
    api_list_emotions,
    api_update_config,
)
from .director_api import (
    api_director_apply,
    api_director_characters,
    api_director_clear,
    api_director_parse,
    api_director_scenes,
    api_director_state,
)
from .logs_api import api_get_logs, api_log_stats
from .profiles_api import (
    api_compile_persona,
    api_delete_profile,
    api_delete_scene_profile,
    api_generate_scene_profile,
    api_list_personas,
    api_list_profiles,
    api_list_providers,
    api_list_scene_profiles,
    api_migrate_characters_to_profiles,
    api_polish_persona,
    api_profile_avatar,
    api_profile_clone_audio,
    api_profile_migrate,
    api_profile_migration_status,
    api_profile_summary,
    api_save_profile,
    api_save_scene_profile,
    api_scene_profile_from_text,
    api_session_persona,
)
from .sessions_api import (
    api_delete_session,
    api_list_sessions,
    api_reset_session,
    api_update_session,
)
from .synthesis_api import api_tts_synthesize
from .voices_api import (
    api_clone_audio,
    api_clone_audio_files,
    api_clone_file,
    api_clone_init,
    api_clone_style,
    api_clone_style_pool,
    api_delete_voice,
    api_design_style_pool,
    api_design_voice,
    api_list_voices,
    api_style_pool_import,
    api_voice_avatar,
)


def register_web_apis(context, plugin) -> None:
    """注册 Voice Studio 插件页全部 REST 端点。"""
    p = "astrbot_plugin_mimo_tts"
    routes = [
        ("config", api_get_config, ["GET"], "获取插件配置"),
        ("config/update", api_update_config, ["POST"], "更新插件配置"),
        ("tts", api_tts_synthesize, ["POST"], "TTS 语音合成"),
        ("voices", api_list_voices, ["GET"], "获取音色列表"),
        ("voices/clone-init", api_clone_init, ["POST"], "初始化克隆"),
        ("voices/clone-file", api_clone_file, ["POST"], "上传克隆音频"),
        ("voices/clone-audio", api_clone_audio, ["POST"], "设置克隆音色参考音频（不存在则创建）"),
        ("voices/clone-audio-files", api_clone_audio_files, ["GET"], "可选克隆参考音频文件列表"),
        ("voices/avatar", api_voice_avatar, ["POST"], "上传/移除音色人物头像"),
        ("voices/design", api_design_voice, ["POST"], "注册设计音色"),
        ("voices/clone-style", api_clone_style, ["POST"], "保存克隆音色风格"),
        (
            "voices/clone-style-pool",
            api_clone_style_pool,
            ["GET"],
            "克隆音色风格控制池",
        ),
        (
            "voices/design-style-pool",
            api_design_style_pool,
            ["GET"],
            "设计音色风格控制池",
        ),
        ("voices/style-pool", api_style_pool_import, ["POST"], "批量导入音色风格池"),
        ("voices/delete", api_delete_voice, ["POST"], "删除音色"),
        ("personas", api_list_personas, ["GET"], "AstrBot 人格列表"),
        ("personas/compile", api_compile_persona, ["POST"], "人格编译为风格档案草稿"),
        ("personas/polish", api_polish_persona, ["POST"], "AI 优化档案风格文本"),
        ("providers", api_list_providers, ["GET"], "可用对话模型列表"),
        ("sessions/persona", api_session_persona, ["GET"], "会话当前人格"),
        ("profiles", api_list_profiles, ["GET"], "风格档案列表"),
        ("profiles/summary", api_profile_summary, ["GET"], "风格档案分类计数摘要"),
        ("profiles/save", api_save_profile, ["POST"], "保存风格档案"),
        ("profiles/delete", api_delete_profile, ["POST"], "删除风格档案"),
        ("profiles/avatar", api_profile_avatar, ["POST"], "上传/移除风格档案人物头像"),
        ("profiles/clone-audio", api_profile_clone_audio, ["POST"], "上传/校验风格档案克隆参考音频"),
        ("profiles/migration", api_profile_migration_status, ["GET"], "检测待迁移的旧版自定义音色"),
        ("profiles/migrate", api_profile_migrate, ["POST"], "将旧版自定义音色迁移为风格档案"),
        ("profiles/migrate-characters", api_migrate_characters_to_profiles, ["POST"], "将旧导演角色库迁移为风格档案"),
        ("sessions", api_list_sessions, ["GET"], "获取会话配置列表"),
        ("sessions/update", api_update_session, ["POST"], "更新会话配置"),
        ("sessions/delete", api_delete_session, ["POST"], "删除会话配置"),
        ("sessions/reset", api_reset_session, ["POST"], "重置会话配置"),
        ("emotions", api_list_emotions, ["GET"], "获取情感列表"),
        ("constants", api_get_constants, ["GET"], "获取常量数据"),
        ("health", api_health, ["GET"], "健康检查"),
        ("logs", api_get_logs, ["GET"], "获取插件日志"),
        ("logs/stats", api_log_stats, ["GET"], "日志统计"),
        ("director/scenes", api_director_scenes, ["GET"], "导演内置场景与角色"),
        ("director/characters", api_director_characters, ["GET"], "导演角色库列表"),
        ("director/state", api_director_state, ["GET"], "导演会话状态"),
        ("director/parse", api_director_parse, ["POST"], "解析导演场景描述"),
        ("director/apply", api_director_apply, ["POST"], "应用导演场景到会话"),
        ("director/clear", api_director_clear, ["POST", "GET"], "清除导演场景"),
        ("scene-profiles", api_list_scene_profiles, ["GET"], "场景风格档案库列表"),
        ("scene-profiles/save", api_save_scene_profile, ["POST"], "保存场景档案"),
        ("scene-profiles/delete", api_delete_scene_profile, ["POST"], "删除场景档案"),
        ("scene-profiles/from-text", api_scene_profile_from_text, ["POST"], "从自定义描述保存场景档案"),
        ("scene-profiles/generate", api_generate_scene_profile, ["POST"], "LLM 生成场景档案草稿"),
    ]
    for path, fn, methods, desc in routes:
        context.register_web_api(f"/{p}/{path}", partial(fn, plugin), methods, desc)
