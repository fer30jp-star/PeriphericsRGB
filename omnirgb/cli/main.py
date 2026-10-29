"""
OmniRGB - Command Line Interface (CLI)
Allows controlling gaming keyboards and mice directly from scripts or terminal.
"""

import sys
import argparse
from typing import Optional
from omnirgb.core.detector import PeripheralDetector
from omnirgb.core.enums import DeviceType, KeyboardZone, LightingMode, RGBColor
from omnirgb.core.device import KeyboardDevice, MouseDevice
from omnirgb.core.profile import ProfileManager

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
    """Set primary color for a device."""
    devs = PeripheralDetector.scan()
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

    color = RGBColor.from_hex(args.color)
    target.primary_color = color
    ok = target.apply_lighting()
    if ok:
        print(f"✅ Color {format_color(args.color)} aplicado a {target.display_name}")
    else:
        print(f"⚠️  No se pudo escribir en el hardware de {target.display_name}. Requiere permisos udev (ejecuta: sudo omnirgb install-udev).")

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
        print(f"⚠️  No se pudo escribir en {target.display_name}. Requiere permisos udev (ejecuta: sudo omnirgb install-udev).")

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

def cmd_install_udev(args):
    """Install udev rules to /etc/udev/rules.d/."""
    import os
    import shutil
    import subprocess

    scripts_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "scripts")
    rule_src = os.path.join(scripts_dir, "70-omnirgb.rules")
    if not os.path.exists(rule_src):
        rule_src = os.path.join(scripts_dir, "99-omnirgb.rules")
    rule_dest = "/etc/udev/rules.d/70-omnirgb.rules"
    old_dest = "/etc/udev/rules.d/99-omnirgb.rules"

    if os.geteuid() != 0:
        print("🔒 Esta acción requiere privilegios de administrador.")
        print("Ejecuta:")
        print("  sudo omnirgb install-udev")
        return

    try:
        if os.path.exists(old_dest):
            try:
                os.remove(old_dest)
            except Exception:
                pass
        shutil.copyfile(rule_src, rule_dest)
        subprocess.run(["udevadm", "control", "--reload-rules"], check=True)
        subprocess.run(["udevadm", "trigger", "--subsystem-match=hidraw", "--action=change"], check=False)
        subprocess.run(["udevadm", "trigger", "--subsystem-match=usb", "--action=change"], check=False)
        subprocess.run(["udevadm", "trigger"], check=True)
        print("✅ Reglas udev instaladas con éxito en:", rule_dest)
        print("✅ Acceso directo a teclados y ratones habilitado sin sudo.")
    except Exception as e:
        print(f"❌ Error al instalar reglas udev: {e}")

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
    p_col = sub.add_parser("set-color", help="Establecer color primario")
    p_col.add_argument("--device", "-d", required=True, help="ID o tipo de dispositivo (keyboard, mouse, royuan, evision)")
    p_col.add_argument("--color", "-c", required=True, help="Código de color HEX (#00FFC8)")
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
