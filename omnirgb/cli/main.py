"""
OmniRGB - Command Line Interface (CLI)
Allows controlling gaming keyboards and mice directly from scripts or terminal.
"""

import sys
import argparse
import threading
from typing import Optional
from omnirgb.core.detector import PeripheralDetector
from omnirgb.core.enums import DeviceType, KeyboardZone, LightingMode, RGBColor, ColorMode
from omnirgb.core.device import KeyboardDevice, MouseDevice
from omnirgb.core.profile import ProfileManager
from omnirgb.core.layout import parse_keys_from_input, get_key_display_label, normalize_key_str

def format_color(hex_str: str) -> str:
    """Return ANSI color preview."""
    try:
        c = RGBColor.from_hex(hex_str)
        return f"\033[38;2;{c.r};{c.g};{c.b}m■ {hex_str}\033[0m"
    except Exception:
        return hex_str

def cmd_scan(args):
    """Scan and print connected keyboards and mice."""
    devs = PeripheralDetector.scan()
    print("\n🔍 Escaneando periféricos conectados (Teclados y Ratones):")
    print("=" * 65)
    if not devs:
        print("  No se detectaron teclados ni ratones compatibles.")
        return

    for idx, d in enumerate(devs, 1):
        dev_type = "⌨️  TECLADO" if d.device_type == DeviceType.KEYBOARD else "🖱️  RATÓN  "
        print(f"[{idx}] {dev_type} : {d.display_name}")
        print(f"     ID        : {d.device_id}")
        print(f"     Hardware  : VID 0x{d.vendor_id:04x} | PID 0x{d.product_id:04x}")
        print(f"     Endpoint  : {d.hidraw_path or 'N/A'}")
        print(f"     Conexión  : {d.connection_type.value}")
        status = "✅ Lectura/Escritura OK" if d.is_writable else "⚠️  Requiere permisos udev"
        print(f"     Permisos  : {status}")

        if isinstance(d, MouseDevice):
            d.refresh_battery()
            if d.battery_percent is not None:
                print(f"     Batería   : {d.battery_percent}% ({d.battery_status or 'Conectado'})")
            print(f"     DPI Actual: {d.current_dpi} DPI")
            print(f"     Tasa      : {d.polling_rate} Hz")
        print("-" * 65)

def cmd_battery(args):
    """Display battery levels of connected wireless mice."""
    devs = PeripheralDetector.scan()
    found = False
    for d in devs:
        if isinstance(d, MouseDevice):
            found = True
            d.refresh_battery()
            bat_str = f"{d.battery_percent}%" if d.battery_percent is not None else "Alimentación cableada"
            print(f"🔋 {d.display_name}: {bat_str} [{d.battery_status or 'Normal'}]")
    if not found:
        print("No se encontraron ratones inalámbricos con reporte de batería.")

def cmd_set_color(args):
    """Set primary color, effect, speed, or preset for a device."""
    devs = PeripheralDetector.scan()
    mgr = ProfileManager()
    mgr.load_active_profile_to_devices(devs)

    target = None
    query = args.device.strip().lower()

    for d in devs:
        dev_id = d.device_id.lower()
        custom = d.custom_label.lower()
        name = d.name.lower()
        if (
            query in [dev_id, custom, name]
            or query in dev_id
            or query in custom
            or query in name
            or (query in ["keyboard", "teclado"] and d.device_type == DeviceType.KEYBOARD)
            or (query in ["mouse", "raton", "ratón"] and d.device_type == DeviceType.MOUSE)
        ):
            target = d
            break

    if not target:
        print(f"❌ Error: Dispositivo '{args.device}' no encontrado. Usa 'omnirgb scan' para listar.")
        return

    # Check for preset
    if hasattr(args, "preset") and args.preset:
        from omnirgb.core.enums import POPULAR_COLOR_PRESETS
        pkey = args.preset.strip().lower()
        found_p = next((p for p in POPULAR_COLOR_PRESETS if p.id == pkey), None)
        if found_p:
            target.primary_color = found_p.primary
            target.secondary_color = found_p.secondary
            if pkey == "matrix":
                target.lighting_mode = LightingMode.DIGITAL_RAIN
            print(f"🎨 Aplicando preset armónico '{found_p.name}'...")
        elif hasattr(target, "apply_oem_preset"):
            ok_oem = target.apply_oem_preset(pkey)
            mgr.save_device_state(target)
            if ok_oem:
                print(f"✅ Preset OEM '{pkey.upper()}' aplicado con éxito a {target.display_name}")
            else:
                print(f"❌ No se pudo aplicar preset OEM '{pkey}'.")
            return

    if args.color:
        color = RGBColor.from_hex(args.color)
        target.primary_color = color
        target.color_mode = ColorMode.SINGLE

    if hasattr(args, "color_mode") and args.color_mode:
        cm_str = args.color_mode.strip().lower()
        if cm_str in ["multicolor", "spectrum", "rainbow"]:
            target.color_mode = ColorMode.MULTICOLOR_SIMULTANEOUS
        elif cm_str in ["cycle", "sincronizado", "ciclo"]:
            target.color_mode = ColorMode.COLOR_CYCLE
        elif cm_str in ["random", "aleatorio", "aleatorios"]:
            target.color_mode = ColorMode.RANDOM_COLORS
        elif cm_str in ["single", "fijo", "unico", "único"]:
            target.color_mode = ColorMode.SINGLE
        elif cm_str in ["palette", "bicolor", "dual"]:
            target.color_mode = ColorMode.DUAL_PALETTE

    if hasattr(args, "effect") and args.effect:
        eff_str = args.effect.strip().lower()
        effect_map = {
            "matrix": LightingMode.DIGITAL_RAIN,
            "rain": LightingMode.DIGITAL_RAIN,
            "sound": LightingMode.SOUND_REACTIVE,
            "audio": LightingMode.SOUND_REACTIVE,
            "wave": LightingMode.COLOR_WAVE,
            "breathing": LightingMode.BREATHING,
            "spectrum": LightingMode.SPECTRUM_CYCLE,
            "rainbow": LightingMode.RAINBOW_CIRCLE,
            "meteor": LightingMode.METEOR,
            "clouds": LightingMode.CLOUDS,
            "starlight": LightingMode.STARLIGHT,
            "static": LightingMode.STATIC,
            "off": LightingMode.OFF,
        }
        if eff_str in effect_map:
            target.lighting_mode = effect_map[eff_str]
        else:
            for em in LightingMode:
                if eff_str in [em.value.lower(), em.name.lower()]:
                    target.lighting_mode = em
                    break

    if hasattr(args, "speed") and args.speed is not None:
        target.speed = max(0, min(100, args.speed))

    ok = target.apply_lighting()
    mgr.save_device_state(target)
    if ok:
        print(f"✅ Efecto '{target.lighting_mode.value}' con color {format_color(target.primary_color.to_hex())} y velocidad {target.speed}% aplicado a {target.display_name}")
    else:
        print(f"⚠️  No se pudo escribir en el hardware de {target.display_name}. Requiere permisos udev (ejecuta: omnirgb install-udev).")

def cmd_set_dpi(args):
    """Set mouse DPI."""
    devs = PeripheralDetector.scan()
    target = None
    for d in devs:
        if isinstance(d, MouseDevice):
            target = d
            break

    if not target:
        print("❌ Error: No se encontró ningún ratón compatible.")
        return

    ok = target.set_dpi(args.dpi)
    if ok:
        print(f"✅ DPI establecido en {args.dpi} para {target.display_name}")
    else:
        print(f"⚠️  No se pudo escribir en {target.display_name}. Requiere permisos udev (ejecuta: omnirgb install-udev).")

def cmd_profile(args):
    """Manage profiles."""
    mgr = ProfileManager()
    if args.list:
        print("\n📋 Perfiles disponibles:")
        for p in mgr.list_profiles():
            print(f"  • {p}")
    elif args.apply:
        data = mgr.load_profile(args.apply)
        if not data:
            print(f"❌ Perfil '{args.apply}' no encontrado.")
            return
        devs = PeripheralDetector.scan()
        mgr.apply_profile_to_devices(data, devs)
        print(f"✅ Perfil '{args.apply}' aplicado a todos los dispositivos conectados.")

def cmd_group(args):
    """Manage keyboard key groups via CLI."""
    devs = PeripheralDetector.scan()
    mgr = ProfileManager()
    mgr.load_active_profile_to_devices(devs)

    target = None
    query = (args.device or "keyboard").strip().lower()

    for d in devs:
        if isinstance(d, KeyboardDevice):
            dev_id = d.device_id.lower()
            custom = d.custom_label.lower()
            name = d.name.lower()
            if (
                query in [dev_id, custom, name, "keyboard", "teclado"]
                or query in dev_id
                or query in custom
                or query in name
            ):
                target = d
                break

    if not target:
        print(f"❌ Error: Teclado '{args.device}' no encontrado. Usa 'omnirgb scan' para listar.")
        return

    if args.list:
        print(f"\n🏷️  Grupos configurados para {target.display_name}:")
        if not target.groups:
            print("  No hay grupos configurados actualmente.")
        for g in target.groups.values():
            color_prev = format_color(g.color.to_hex())
            key_labels = [get_key_display_label(k) for k in g.keys]
            keys_str = ", ".join(key_labels) if key_labels else "(Todo el teclado)"
            print(f"  • [{g.name}] (Efecto: {g.effect.value} | Color: {color_prev}) — {len(g.keys)} teclas:")
            print(f"      {keys_str}")
        return

    if args.add:
        name = args.add
        hex_col = args.color or "#00FF66"
        color = RGBColor.from_hex(hex_col)
        norm_keys = parse_keys_from_input(args.keys) if args.keys else []

        effect = LightingMode.STATIC
        if hasattr(args, "effect") and args.effect:
            for em in LightingMode:
                if args.effect.strip().lower() in [em.value.lower(), em.name.lower()]:
                    effect = em
                    break

        target.create_group(name=name, color=color, keys=norm_keys, effect=effect)
        ok = target.apply_lighting()
        mgr.save_device_state(target)
        print(f"✅ Grupo '{name}' creado con {len(norm_keys)} teclas, efecto '{effect.value}' y color {format_color(hex_col)}.")
        if not ok:
            print(f"⚠️  No se pudo escribir en el hardware de {target.display_name}. Requiere permisos udev.")
        return

    if args.remove:
        grp_name = args.remove.strip().lower()
        found_id = None
        for gid, g in target.groups.items():
            if g.id.lower() == grp_name or g.name.lower() == grp_name:
                found_id = gid
                break
        if found_id:
            target.delete_group(found_id)
            target.apply_lighting()
            mgr.save_device_state(target)
            print(f"✅ Grupo '{args.remove}' eliminado. Las teclas regresaron al color general.")
        else:
            print(f"❌ Grupo '{args.remove}' no encontrado.")

def cmd_install_udev(args):
    """Install udev rules to /etc/udev/rules.d/."""
    import os
    import subprocess

    scripts_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "scripts")
    rule_src = os.path.join(scripts_dir, "70-omnirgb.rules")
    if not os.path.exists(rule_src):
        rule_src = os.path.join(scripts_dir, "99-omnirgb.rules")
    rule_dest = "/etc/udev/rules.d/70-omnirgb.rules"
    old_dest = "/etc/udev/rules.d/99-omnirgb.rules"

    cmd_prefix = [] if os.geteuid() == 0 else ["sudo"]
    if cmd_prefix:
        print("Elevando privilegios con sudo para copiar reglas udev...")

    try:
        if os.path.exists(old_dest):
            subprocess.run(cmd_prefix + ["rm", "-f", old_dest], check=False)
        subprocess.run(cmd_prefix + ["cp", rule_src, rule_dest], check=True)
        subprocess.run(cmd_prefix + ["udevadm", "control", "--reload-rules"], check=True)
        subprocess.run(cmd_prefix + ["udevadm", "trigger", "--subsystem-match=hidraw", "--action=change"], check=False)
        subprocess.run(cmd_prefix + ["udevadm", "trigger", "--subsystem-match=usb", "--action=change"], check=False)
        subprocess.run(cmd_prefix + ["udevadm", "trigger"], check=True)
        print("✅ Reglas udev instaladas con éxito en:", rule_dest)
        print("✅ Acceso directo a teclados y ratones habilitado sin sudo.")
    except Exception as e:
        print(f"❌ Error al instalar reglas udev: {e}")

def cmd_calibrate(args):
    """
    Interactive per-key LED calibration: lights one LED index at a time and asks
    which key lit up. The result overrides the driver's built-in LED map.
    """
    from omnirgb.core.device import save_calibrated_led_map, load_calibrated_led_map

    devs = PeripheralDetector.scan()
    query = (args.device or "evision").lower()
    target = next((d for d in devs if isinstance(d, KeyboardDevice) and
                   (query in d.device_id.lower() or query in d.name.lower())), None)
    if not target:
        print(f"❌ Teclado '{args.device}' no encontrado (usa 'omnirgb scan').")
        return
    if not target.supports_per_key or not target.led_probe_safe:
        print(f"❌ {target.display_name} no se puede calibrar LED por LED.")
        print(f"   {target.per_key_note}")
        return

    if args.layout:
        target.layout_name = args.layout
    mapping = dict(load_calibrated_led_map(target.vendor_id, target.product_id, target.layout_id))
    first = args.start
    last = args.end if args.end is not None else target.led_slots() - 1
    print(f"🔦 Calibrando {target.display_name} (layout {target.layout_id}): LEDs {first}..{last}.")
    print("   Escribe la tecla que se encendió (ej: w, space, f1, g2), Enter = ninguna, 'salir' = terminar.")
    color = RGBColor(255, 255, 255)

    current = [first]
    stop = threading.Event()

    def keepalive():
        while not stop.wait(0.15):
            target.send_led_colors({current[0]: color})
    if target.needs_keepalive():
        threading.Thread(target=keepalive, daemon=True).start()

    try:
        for idx in range(first, last + 1):
            current[0] = idx
            if not target.send_led_colors({idx: color}):
                print("❌ No se pudo escribir en el teclado (¿permisos udev?).")
                return
            ans = input(f"  LED {idx:3d} → ").strip()
            if ans.lower() == "salir":
                break
            if not ans:
                continue
            # Unknown names are kept as new keys: special keyboards have their own
            key_id = normalize_key_str(ans) or normalize_key_str(f"KEY_{ans.upper()}")
            if not key_id:
                if not ans.replace("_", "").isalnum():
                    print("     (nombre no válido, se omite)")
                    continue
                key_id = f"KEY_{ans.upper()}"
            mapping = {k: v for k, v in mapping.items() if v != idx}
            mapping[key_id] = idx
            print(f"     {key_id} = {idx}")
    finally:
        stop.set()
        path = save_calibrated_led_map(target.vendor_id, target.product_id, mapping, target.layout_id)
        print(f"💾 Calibración guardada en {path} ({len(mapping)} teclas).")
        target.end_direct()
        target.apply_native()


def main():
    parser = argparse.ArgumentParser(
        prog="omnirgb",
        description="OmniRGB — Controlador Universal de Teclados y Ratones para Linux"
    )
    sub = parser.add_subparsers(dest="command")

    # install-udev
    p_udev = sub.add_parser("install-udev", help="Instalar reglas udev en el sistema para acceso sin root")
    p_udev.set_defaults(func=cmd_install_udev)

    # scan
    p_scan = sub.add_parser("scan", help="Escanear y mostrar periféricos conectados")
    p_scan.set_defaults(func=cmd_scan)

    # battery
    p_bat = sub.add_parser("battery", help="Consultar estado de batería de ratones inalámbricos")
    p_bat.set_defaults(func=cmd_battery)

    # set-color
    p_col = sub.add_parser("set-color", help="Establecer color, efecto, velocidad o preset")
    p_col.add_argument("--device", "-d", required=True, help="ID o tipo de dispositivo (keyboard, mouse, royuan, evision)")
    p_col.add_argument("--color", "-c", help="Código de color HEX (#00FFC8)")
    p_col.add_argument("--effect", "-e", help="Efecto (matrix, wave, breathing, starlight, meteor, static...)")
    p_col.add_argument("--color-mode", "-m", choices=["single", "multicolor", "cycle", "random", "palette"], help="Modo de color (single, multicolor, cycle, random, palette)")
    p_col.add_argument("--speed", "-s", type=int, help="Velocidad (0 a 100)")
    p_col.add_argument("--preset", "-p", help="Preset armónico o de juego (matrix, cyberpunk, synthwave, tokyo, fps, mmo, moba, rts)")
    p_col.set_defaults(func=cmd_set_color)

    # set-dpi
    p_dpi = sub.add_parser("set-dpi", help="Establecer resolución de sensor (DPI) del ratón")
    p_dpi.add_argument("--dpi", type=int, required=True, help="Valor de DPI (100 - 25600)")
    p_dpi.set_defaults(func=cmd_set_dpi)

    # profile
    p_prof = sub.add_parser("profile", help="Administración de perfiles")
    p_prof.add_argument("--list", "-l", action="store_true", help="Listar perfiles guardados")
    p_prof.add_argument("--apply", "-a", type=str, help="Cargar y aplicar perfil por nombre")
    p_prof.set_defaults(func=cmd_profile)

    # group
    p_grp = sub.add_parser("group", help="Administrar grupos de teclas, efectos y colores prioritarios")
    p_grp.add_argument("--device", "-d", default="keyboard", help="Dispositivo teclado (royuan, evision, keyboard)")
    p_grp.add_argument("--list", "-l", action="store_true", help="Listar grupos de teclas")
    p_grp.add_argument("--add", "-a", type=str, help="Nombre del nuevo grupo")
    p_grp.add_argument("--effect", "-e", type=str, default="Static", help="Efecto (Static, Breathing, Color Wave, Rainbow Circle...)")
    p_grp.add_argument("--color", "-c", type=str, help="Color del grupo en formato HEX (#00FF00)")
    p_grp.add_argument("--keys", "-k", type=str, help="Teclas o texto escrito (ej: asdw o W,A,S,D)")
    p_grp.add_argument("--remove", "-r", type=str, help="Nombre o ID del grupo a eliminar")
    p_grp.set_defaults(func=cmd_group)

    # calibrate
    p_cal = sub.add_parser("calibrate", help="Calibrar el mapa de LEDs por tecla (enciende un LED a la vez)")
    p_cal.add_argument("--device", "-d", default="evision", help="Teclado a calibrar (evision, royuan...)")
    p_cal.add_argument("--start", type=int, default=0, help="Primer índice de LED")
    p_cal.add_argument("--end", type=int, default=None, help="Último índice de LED (por defecto, el último del teclado)")
    p_cal.add_argument("--layout", help="Layout a calibrar (full_104, redragon_k585...)")
    p_cal.set_defaults(func=cmd_calibrate)

    # gui
    p_gui = sub.add_parser("gui", help="Iniciar interfaz gráfica interactiva")
    p_gui.set_defaults(func=lambda args: _launch_gui())

    args = parser.parse_args()
    if hasattr(args, "func"):
        args.func(args)
    else:
        # Default to launching GUI if no args
        _launch_gui()

def _launch_gui():
    from omnirgb.gui.app import run_gui
    sys.exit(run_gui())

if __name__ == "__main__":
    main()
