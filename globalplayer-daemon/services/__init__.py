#X-Seti - Nov 2026 - GlobalPlayer - service plugin loader
"""
Loads service plugins:
  * built-in modules in this package (spotify, deezer)
  * user plugins: ~/.config/globalplayer/services/*.py

A plugin module must define PLUGIN_CLASS (a ServicePlugin subclass) with a
unique `id`. User plugins with the same id as a built-in override it.
Plugins can be disabled in config.json:
    "services": {"disabled": ["deezer"]}
"""
import os, glob, importlib, importlib.util, traceback

from .base import ServiceContext, ServicePlugin, MprisServicePlugin

BUILTIN_MODULES = ("spotify", "deezer", "youtube")
USER_PLUGIN_DIR = os.path.expanduser("~/.config/globalplayer/services")

__all__ = ["ServiceContext", "ServicePlugin", "MprisServicePlugin", "load_plugins", "USER_PLUGIN_DIR"]


def _instantiate(module, ctx, plugins, origin):
    cls = getattr(module, "PLUGIN_CLASS", None)
    if not (isinstance(cls, type) and issubclass(cls, ServicePlugin)):
        ctx.log(f"Service plugin {origin}: no PLUGIN_CLASS, skipped")
        return
    if cls.id in ("radio", "media", "base", ""):
        ctx.log(f"Service plugin {origin}: reserved id '{cls.id}', skipped")
        return
    plugins[cls.id] = cls(ctx)
    ctx.log(f"Service plugin loaded: {cls.id} ({origin})")


def load_plugins(ctx, user_dir=USER_PLUGIN_DIR):
    plugins = {}
    for name in BUILTIN_MODULES:
        try:
            _instantiate(importlib.import_module(f"{__name__}.{name}"), ctx, plugins, f"built-in {name}")
        except Exception:
            ctx.log(f"Service plugin {name} failed to load:\n{traceback.format_exc()}")
    if user_dir and os.path.isdir(user_dir):
        for path in sorted(glob.glob(os.path.join(user_dir, "*.py"))):
            modname = "gp_user_service_" + os.path.splitext(os.path.basename(path))[0]
            try:
                spec = importlib.util.spec_from_file_location(modname, path)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                _instantiate(mod, ctx, plugins, path)
            except Exception:
                ctx.log(f"Service plugin {path} failed to load:\n{traceback.format_exc()}")
    disabled = set((ctx.cfg.get("services") or {}).get("disabled") or [])
    return {k: v for k, v in plugins.items() if k not in disabled}
