#!/usr/bin/env python3
"""Diagrama físico (ER) generado desde el catálogo de PostgreSQL — ingeniería inversa del esquema real."""
import subprocess, sys
db = sys.argv[1] if len(sys.argv) > 1 else 'brazo6gdl'
def q(sql):
    out = subprocess.run(['psql', '-X', '-At', '-F', '|', '-d', db, '-c', sql], capture_output=True, text=True, check=True).stdout
    return [l.split('|') for l in out.strip().splitlines() if l]
cols = q("""SELECT c.table_name, c.column_name,
  CASE WHEN c.data_type='character varying' THEN 'VARCHAR('||c.character_maximum_length||')'
       WHEN c.data_type='double precision' THEN 'FLOAT'
       WHEN c.data_type LIKE 'timestamp%' THEN 'TIMESTAMP'
       ELSE upper(c.data_type) END, c.is_nullable,
  EXISTS(SELECT 1 FROM information_schema.key_column_usage k JOIN information_schema.table_constraints tc
         USING (constraint_schema, constraint_name) WHERE tc.constraint_type='PRIMARY KEY'
         AND k.table_name=c.table_name AND k.column_name=c.column_name AND k.table_schema=c.table_schema),
  EXISTS(SELECT 1 FROM information_schema.key_column_usage k JOIN information_schema.table_constraints tc
         USING (constraint_schema, constraint_name) WHERE tc.constraint_type='FOREIGN KEY'
         AND k.table_name=c.table_name AND k.column_name=c.column_name AND k.table_schema=c.table_schema)
FROM information_schema.columns c WHERE c.table_schema='telemetria'
  AND c.table_name IN (SELECT table_name FROM information_schema.tables
                      WHERE table_schema='telemetria' AND table_type='BASE TABLE') ORDER BY c.table_name, c.ordinal_position""")
fks = q("""SELECT DISTINCT tc.table_name, ccu.table_name FROM information_schema.table_constraints tc
  JOIN information_schema.constraint_column_usage ccu USING (constraint_schema, constraint_name)
  WHERE tc.constraint_type='FOREIGN KEY' AND tc.table_schema='telemetria'""")
grupos = {'planta': 'p', 'lazo': 'p', 'funcion_isa': 'p', 'instrumento': 'p', 'config_driver': 'p', 'variable': 'p',
          'instrumento_variable': 'p', 'rol': 'u', 'permiso': 'u', 'rol_permiso': 'u', 'usuario': 'u', 'sesion': 'u',
          'auditoria': 'u', 'tarea': 'o', 'historico_telemetria': 'o', 'telemetria_cuarentena': 'o', 'alarma': 'o', 'evento_alarma': 'o',
          'ensayo_escalon': 'e', 'ensayo_muestra': 'e', 'modelo_identificado': 'e',
          'validacion_modelo': 'e', 'modelo_discreto': 'e', 'coeficiente_discreto': 'e'}
color = {'p': '#0B3C7D', 'u': '#6A3FA0', 'o': '#2E7D32', 'e': '#E07B00'}
tablas = {}
for t, c, ty, nul, pk, fk in cols:
    tablas.setdefault(t, []).append((c, ty, nul == 'YES', pk == 't', fk == 't'))
L = ['digraph ER {', 'graph [rankdir=LR, splines=ortho, nodesep=0.35, ranksep=0.9, fontname="Helvetica"];',
     'node [shape=plain, fontname="Helvetica", fontsize=9]; edge [arrowhead=crow, arrowtail=tee, dir=both, color="#555555", penwidth=0.9];']
for t, cs in tablas.items():
    col = color[grupos.get(t, 'p')]
    filas = ''.join(
        f'<tr><td align="left" port="{c}">{"<b>" if pk else ""}{"<i>" if fk and not pk else ""}{c}'
        f'{"</i>" if fk and not pk else ""}{"</b>" if pk else ""}{" (PK)" if pk else ""}{" (FK)" if fk else ""}</td>'
        f'<td align="left"><font color="#555555">{ty}{"" if nul else " NN"}</font></td></tr>' for c, ty, nul, pk, fk in cs)
    L.append(f'{t} [label=<<table border="1" cellborder="0" cellspacing="0" cellpadding="2" color="{col}">'
             f'<tr><td colspan="2" bgcolor="{col}"><font color="white"><b>{t}</b></font></td></tr>{filas}</table>>];')
for hijo, padre in fks:
    L.append(f'{padre} -> {hijo};')
L.append('}')
open('B6G-DB-03_fisico_postgresql.dot', 'w').write('\n'.join(L))
subprocess.run(['dot', '-Tpdf', 'B6G-DB-03_fisico_postgresql.dot', '-o', 'B6G-DB-03_fisico_postgresql.pdf'], check=True)
print(len(tablas), 'tablas,', len(fks), 'relaciones')
