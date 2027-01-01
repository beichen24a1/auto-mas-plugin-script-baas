"""BAAS Tauri 专项入口。"""

from auto_mas_core import ScriptAdapterPlugin, ScriptTypeDecl, TaskMode

from .config import BAASConfig, BAASUserConfig
from .plan import BAASPlanConfig
from .worker import BAASExpander


class BAASAdapter(ScriptAdapterPlugin):
    script_type_key = "BAAS"
    decl = ScriptTypeDecl(
        script_type=BAASConfig,
        user_type=BAASUserConfig,
        plan_type=BAASPlanConfig,
        expander_class=BAASExpander,
        supported_modes=(TaskMode.AUTO_PROXY,),
        activity_game="bluearchive",
    )


PLUGIN = BAASAdapter
