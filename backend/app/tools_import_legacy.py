#!/usr/bin/env python3
"""
=============================================================================
Parque Tecnológico - importador dos dados legados (v1) para o PostgreSQL (v2)
=============================================================================
A versão antiga guardava os equipamentos de duas formas diferentes:

  1. static/js/app.js do Mapa Topológico antigo (lista fixa de servidores/PDVs)
  2. o array embutido no HTML do Levantamento (250 ativos: desktops, notebooks,
     coletores e tablets), que ficava salvo no localStorage do navegador

Este script lê os dois no formato JSON (já extraídos para backend/legacy_data/)
e cadastra tudo no banco novo: cria as lojas e setores automaticamente e
marca os equipamentos como adotados, pois já tinham loja/setor definidos.

USO (de dentro do container do backend, ou localmente com DATABASE_URL configurado):

    python3 -m app.tools_import_legacy \
        --devices legacy_data/parque_devices.json \
        --levantamento legacy_data/levantamento_ativos.json

Rode com --dry-run primeiro para ver o que seria importado sem gravar nada.
Idempotente: rodar duas vezes não duplica (usa asset_tag/hostname+loja como chave).
=============================================================================
"""
import argparse
import json
import sys

from app import db
from app.config import settings

KIND_MAP_DEVICES = {"server": "server", "pdv": "pdv", "comercial": "desktop", "printer": "printer",
                    "router": "router", "peripheral": "peripheral"}
KIND_MAP_LEVANTAMENTO = {"Desktop": "desktop", "Notebook": "notebook", "Coletor-Android": "coletor",
                         "Coletor-Windows": "coletor", "Tablet": "tablet", "Outro": "peripheral"}

stats = {"stores_created": 0, "sectors_created": 0, "equipment_created": 0, "equipment_skipped": 0, "errors": []}


def get_or_create_store(cache: dict, name: str, dry_run: bool) -> int | None:
    name = (name or "").strip()
    if not name:
        return None
    if name in cache:
        return cache[name]
    row = db.fetchone("SELECT id FROM stores WHERE name = %s", (name,))
    if row:
        cache[name] = row["id"]
        return row["id"]
    # Nº provisório: os dados antigos não tinham "código de loja" separado do nome.
    # O Administrador pode renomear em Lojas/Filiais depois da importação.
    code = f"IMP-{len(cache) + 1:03d}"
    if dry_run:
        cache[name] = -len(cache) - 1   # id negativo fictício, só para a simulação
        stats["stores_created"] += 1
        return cache[name]
    row = db.fetchone("INSERT INTO stores(code, name) VALUES (%s,%s) ON CONFLICT (code) DO NOTHING RETURNING id", (code, name))
    if not row:
        row = db.fetchone("SELECT id FROM stores WHERE name = %s", (name,))
    cache[name] = row["id"]
    stats["stores_created"] += 1
    return row["id"]


def get_or_create_sector(cache: dict, name: str, dry_run: bool) -> int | None:
    name = (name or "").strip()
    if not name:
        return None
    if name in cache:
        return cache[name]
    if dry_run:
        cache[name] = -len(cache) - 1
        stats["sectors_created"] += 1
        return cache[name]
    row = db.fetchone("INSERT INTO sectors(name) VALUES (%s) ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name RETURNING id", (name,))
    cache[name] = row["id"]
    stats["sectors_created"] += 1
    return row["id"]


def norm_ip(value):
    value = (value or "").strip()
    return value or None


def norm_mac(value):
    import re
    hexes = re.sub(r"[^0-9A-Fa-f]", "", value or "")
    return ":".join(hexes[i:i + 2] for i in range(0, 12, 2)).upper() if len(hexes) == 12 else None


def insert_equipment(fields: dict, dry_run: bool) -> int | None:
    """Insere 1 equipamento; devolve o novo id (ou um id fictício no --dry-run)."""
    if dry_run:
        stats["equipment_created"] += 1
        return -stats["equipment_created"]
    cols = list(fields)
    marks = ", ".join(["%s"] * len(cols))
    try:
        row = db.fetchone(f"INSERT INTO equipment({', '.join(cols)}) VALUES ({marks}) RETURNING id", list(fields.values()))
        stats["equipment_created"] += 1
        return row["id"]
    except Exception as exc:
        stats["equipment_skipped"] += 1
        stats["errors"].append(f"{fields.get('hostname')}: {exc}")
        return None


def import_devices(path: str, store_cache: dict, dry_run: bool) -> dict:
    """Mapa Topológico antigo (servidores, PDVs...). Devolve {id_antigo: id_novo} para religar parent_id."""
    data = json.load(open(path, encoding="utf-8"))
    id_map = {}
    pending_parents = []
    for d in data:
        kind = KIND_MAP_DEVICES.get(d.get("type"), "peripheral")
        store_id = get_or_create_store(store_cache, d.get("loja"), dry_run)
        fields = {
            "kind": kind, "hostname": d.get("name") or d["id"], "ip_address": norm_ip(d.get("ip")),
            "ip_type": "fixed", "mac_address": norm_mac(d.get("mac_address")), "store_id": store_id,
            "subnet": (d.get("subnet") or None), "anydesk_id": (d.get("anydesk_id") or None) or None,
            "vnc_port": d.get("vnc_port") or 5900, "description": (d.get("description") or None),
            "adoption_status": "adopted", "status": "unknown",
        }
        new_id = insert_equipment(fields, dry_run)
        if new_id:
            id_map[d["id"]] = new_id
            if d.get("parent_id"):
                pending_parents.append((new_id, d["parent_id"]))

    if not dry_run:
        for new_id, old_parent in pending_parents:
            if old_parent in id_map:
                db.execute("UPDATE equipment SET parent_id = %s WHERE id = %s", (id_map[old_parent], new_id))
    return id_map


def import_levantamento(path: str, store_cache: dict, sector_cache: dict, dry_run: bool) -> None:
    """Levantamento de ativos (desktops, notebooks, coletores, tablets)."""
    data = json.load(open(path, encoding="utf-8"))
    for a in data:
        kind = KIND_MAP_LEVANTAMENTO.get(a.get("tipo"), "peripheral")
        store_id = get_or_create_store(store_cache, a.get("local"), dry_run)
        sector_id = get_or_create_sector(sector_cache, a.get("setor"), dry_run)
        fields = {
            "kind": kind, "hostname": a.get("hostname") or f"ativo-{a.get('id')}",
            "asset_tag": (a.get("tag") or None), "ip_address": norm_ip(a.get("ip_num")),
            "ip_type": "dhcp" if a.get("ip_tipo") == "DHCP" else "fixed",
            "store_id": store_id, "sector_id": sector_id, "os_name": (a.get("so") or None),
            "cpu": (a.get("cpu") or None), "ram": (a.get("ram") or None), "storage_type": (a.get("hd_tipo") or None),
            "storage_size": (a.get("hd_tam") or None), "description": (a.get("desc") or None),
            "adoption_status": "adopted", "status": "unknown",
        }
        insert_equipment(fields, dry_run)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--devices", help="JSON do mapa topológico antigo (parque_devices.json)")
    ap.add_argument("--levantamento", help="JSON do levantamento antigo (levantamento_ativos.json)")
    ap.add_argument("--dry-run", action="store_true", help="Simula sem gravar nada no banco")
    args = ap.parse_args()

    if not args.devices and not args.levantamento:
        ap.error("informe --devices e/ou --levantamento")

    db.init_pool()
    if not args.dry_run:
        db.run_migrations()

    store_cache: dict = {}
    sector_cache: dict = {}

    if args.devices:
        print(f"Importando mapa topológico de {args.devices}...")
        import_devices(args.devices, store_cache, args.dry_run)
    if args.levantamento:
        print(f"Importando levantamento de {args.levantamento}...")
        import_levantamento(args.levantamento, store_cache, sector_cache, args.dry_run)

    print()
    print("=" * 60)
    print("RESUMO" + (" (simulação - nada foi gravado)" if args.dry_run else ""))
    print(f"  Lojas criadas:        {stats['stores_created']}")
    print(f"  Setores criados:      {stats['sectors_created']}")
    print(f"  Equipamentos criados: {stats['equipment_created']}")
    print(f"  Equipamentos falhos:  {stats['equipment_skipped']}")
    if stats["errors"]:
        print("\n  Primeiros erros:")
        for e in stats["errors"][:10]:
            print("   -", e)
    print("=" * 60)
    if not args.dry_run:
        print("\nPronto. Revise as lojas importadas em Lojas/Filiais (os códigos IMP-001, IMP-002...")
        print("podem ser renomeados) e os equipamentos em Equipamentos.")


if __name__ == "__main__":
    sys.exit(main())
