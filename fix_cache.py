import pathlib, ast
p = pathlib.Path("src/ui/pages/flashcards.py")
lines = p.read_text(encoding="utf-8").splitlines()

# Add module-level cache after "from __future__ import annotations"
for i, l in enumerate(lines):
    if 'from __future__ import annotations' in l:
        lines.insert(i+1, '_cache_v2d = None')
        break

# Replace the ov2d block
for i, l in enumerate(lines):
    if 'global _cache_v2d' in l:
        indent = '        '
        lines[i] = indent + 'if _cache_v2d is None:'
        if i+1 < len(lines) and 'if _cache_v2d' in lines[i+1]:
            lines[i+1] = indent + '    _cache_v2d = DiseaseRepository(session).search("", 2000)'
        if i+2 < len(lines) and 'v2d = _cache_v2d' in lines[i+2]:
            lines[i+2] = indent + 'v2d = _cache_v2d'
        break

# Remove standalone "global _cache_fc, _cache_fc_sys" if present
for i, l in enumerate(lines):
    if l.strip().startswith('global _cache_fc'):
        lines.pop(i)
        break

# Fix fc_cache block
for i, l in enumerate(lines):
    if '_fc_exist' in l:
        indent = '        '
        lines[i] = indent + 'global _cache_fc, _cache_fc_sys'
        for j in range(i+1, min(i+6, len(lines))):
            if 'if _fc_exist is None' in lines[j]:
                lines[j] = indent + 'if _cache_fc is None or _cache_fc_sys != ss2:'
            elif 'st.session_state.fc_cache = all_c' in lines[j]:
                lines[j] = indent + '            _cache_fc = all_c'
            elif 'st.session_state.fc_cache_sys = ss2' in lines[j]:
                lines[j] = indent + '            _cache_fc_sys = ss2'
        break

p.write_text("\n".join(lines), encoding="utf-8"); ast.parse("\n".join(lines))
print("Fixed with module-level cache")
