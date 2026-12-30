#!/usr/bin/env python3
# acro_fix.py - SATU patch untuk client SA-MP Android Acropolize (dijalankan workflow sebelum build).
# Menggabungkan semua tahap lama (UI, audio, keyboard, textdraw, kontrol, kendaraan, senjata, sync).
# Tiap patch memeriksa jumlah kecocokan; bila source berbeda dari perkiraan, build berhenti dengan pesan jelas.
import re

M = 'app/src/main'
S = M + '/cpp/samp'


def rd(p):
    with open(p, encoding='latin-1', newline='') as f:
        return f.read()


def wr(p, s):
    with open(p, 'w', encoding='latin-1', newline='') as f:
        f.write(s)


def patch(s, pat, new, name, count=1, flags=re.S):
    n = len(re.findall(pat, s, flags))
    assert n == count, 'PATCH GAGAL [%s]: ditemukan %d, seharusnya %d' % (name, n, count)
    return re.sub(pat, lambda m: new, s, flags=flags)


def patch_keep(s, pat, fn, name, count=1, flags=re.S):
    """seperti patch(), tapi fn(match) -> teks pengganti (bisa memakai grup)"""
    n = len(re.findall(pat, s, flags))
    assert n == count, 'PATCH GAGAL [%s]: ditemukan %d, seharusnya %d' % (name, n, count)
    return re.sub(pat, fn, s, flags=flags)



# ======================================================================== BAGIAN 1 (acro_ui)
# ------------------------------------------------------------------ 1. Musik/audio stream
p = S + '/audiostream.cpp'
s = rd(p)
s = patch(s, r'//if \(!BASS_Init\(-1, 44100, 0\)\) return false;[^\n]*',
          'if (!BASS_Init(-1, 44100, BASS_DEVICE_3D, NULL, NULL) && BASS_ErrorGetCode() != 14) '
          'FLog("BASS_Init gagal: %d", BASS_ErrorGetCode()); // fix: audio stream butuh BASS_Init (14 = sudah aktif)',
          'audio init')
s = patch(s, r'BASS_ChannelPlay\(bassStream, 0\);',
          'if (!bassStream) FLog("Stream gagal dibuka: %d", BASS_ErrorGetCode());\n\tBASS_ChannelPlay(bassStream, 0);',
          'audio log')
wr(p, s)
print('OK  audio stream')

# ------------------------------------------------------------------ 2. Perintah /q dan /quit
p = S + '/gui/samp_widgets/chat.cpp'
s = rd(p)
s = patch(s, r'#include <algorithm>', '#include <algorithm>\n#include <cctype>', 'chat include')
s = patch(s,
          r"if \(input\[0\] == '/'\) pNetGame->SendChatCommand\(input\.c_str\(\)\);\s*else pNetGame->SendChatMessage\(input\.c_str\(\)\);",
          "if (input[0] == '/')\n"
          "\t\t{\n"
          "\t\t\t// Perintah client seperti di PC: /q dan /quit langsung keluar dari game\n"
          "\t\t\tstd::string low = input;\n"
          "\t\t\twhile (!low.empty() && (low.back() == ' ' || low.back() == '\\r' || low.back() == '\\n')) low.pop_back();\n"
          "\t\t\tfor (size_t i = 0; i < low.size(); i++) low[i] = (char)tolower((unsigned char)low[i]);\n"
          "\t\t\tif (low == \"/q\" || low == \"/quit\")\n"
          "\t\t\t{\n"
          "\t\t\t\tpGame->bIsGameExiting = true;\n"
          "\t\t\t\tpNetGame->GetRakClient()->Disconnect(0);\n"
          "\t\t\t\tpJavaWrapper->exitGame();\n"
          "\t\t\t\treturn;\n"
          "\t\t\t}\n"
          "\t\t\tpNetGame->SendChatCommand(input.c_str());\n"
          "\t\t}\n"
          "\t\telse pNetGame->SendChatMessage(input.c_str());",
          'chat /q')
wr(p, s)
print('OK  perintah /q')

# ------------------------------------------------------------------ 3. Tap textdraw jangan bocor ke analog
p = S + '/net/textdrawpool.cpp'
s = rd(p)
a = s.index('bool CTextDrawPool::onTouchEvent')
b = s.index('void CTextDrawPool::SnapshotProcess')
seg = s[a:b]
k = seg.rfind('return true;')
assert k > 0 and seg.count('return true;') == 2, 'PATCH GAGAL [textdraw touch]: struktur fungsi berbeda'
seg = seg[:k] + 'return false; // fix: mode pilih textdraw, jangan teruskan sentuhan ke analog' + seg[k + len('return true;'):]
s = s[:a] + seg + s[b:]
s = patch(s, r'extern UI\* pUI;', 'extern UI* pUI;\nextern void (*AND_TouchEvent)(int type, int num, int posX, int posY);', 'textdraw extern')
s = patch(s, r'pGame->FindPlayerPed\(\)->TogglePlayerControllable\(false\);',
          'pGame->FindPlayerPed()->TogglePlayerControllable(false);\n'
          '        // fix: lepaskan semua jari yang mungkin masih "tertahan" di analog saat mode pilih dimulai\n'
          '        for (int i = 0; i < 3; i++) AND_TouchEvent(1, i, 0, 0);\n'
          '        FLog("SelectTextDraw: aktif");',
          'textdraw release')
wr(p, s)

# jari ke-2/3 harus dilepas dengan nomor yang sama (sebelumnya selalu jari ke-0 -> analog nyangkut)
p = S + '/game/hooks.cpp'
s = rd(p)
a = s.index('void AND_TouchEvent_hook(int type, int num, int posX, int posY)')
b = s.index('/* ====', a)
seg = s[a:b]
assert seg.count('AND_TouchEvent(1, 0, 0, 0)') == 3, 'PATCH GAGAL [hook sentuhan]: ditemukan %d' % seg.count('AND_TouchEvent(1, 0, 0, 0)')
seg = seg.replace('AND_TouchEvent(1, 0, 0, 0)', 'AND_TouchEvent(1, num, 0, 0)')
wr(p, s[:a] + seg + s[b:])
print('OK  sentuhan textdraw dan analog')

# ------------------------------------------------------------------ 3c. Catatan diagnosa mode pilih textdraw (siapa yang menyalakan/mematikan)
p = S + '/net/scriptrpc.cpp'
s = rd(p)
s = patch(s, r'pNetGame->GetTextDrawPool\(\)->SetSelectState\(bEnable \? true : false, dwColor\);',
          'FLog("ScrSelectTextDraw: enable=%d warna=0x%x", bEnable ? 1 : 0, dwColor);\n'
          '\tpNetGame->GetTextDrawPool()->SetSelectState(bEnable ? true : false, dwColor);',
          'log select rpc')
s = patch(s, r'void ScrPlayAudioStream\(RPCParameters\* rpcParams\)\s*\{',
          'void ScrPlayAudioStream(RPCParameters* rpcParams)\n{\n\tFLog("RPC PlayAudioStream diterima dari server");',
          'log audio rpc')
wr(p, s)
p = S + '/net/textdrawpool.cpp'
s = rd(p)
s = patch(s, r'pGame->DisplayHUD\(true\);', 'pGame->DisplayHUD(true);\n        FLog("SelectTextDraw: nonaktif");', 'log select off')
wr(p, s)
print('OK  catatan diagnosa textdraw dan audio')

# ------------------------------------------------------------------ 3d. Info debug di library native (supaya crash bisa dibaca sampai nama fungsi)
p = 'app/build.gradle'
with open(p, encoding='utf-8', newline='') as f:
    s = f.read()
pat = r"(ndk \{\s*abiFilters 'armeabi-v7a', 'arm64-v8a'\s*\})"
assert len(re.findall(pat, s)) == 1, 'PATCH GAGAL [gradle ndk]'
s = re.sub(pat, lambda m: m.group(1) + '\n\n        externalNativeBuild {\n            cmake {\n                cFlags "-g"\n                cppFlags "-g"\n            }\n        }', s)
with open(p, 'w', encoding='utf-8', newline='') as f:
    f.write(s)
print('OK  info debug native')

# ------------------------------------------------------------------ 3e. Pratinjau model textdraw: hemat memori dan aman di HP RAM kecil
p = S + '/game/snapshothelper.cpp'
s = rd(p)
# tekstur jangan dibuat dari raster kosong (crash di dalam library game)
s = patch(s, r'RwTexture\* bufferTexture = RwTextureCreate\(raster\);',
          'RwTexture* bufferTexture = raster ? RwTextureCreate(raster) : nullptr;', 'snapshot raster', count=3)
# model kendaraan/objek yang selesai dipakai pratinjau dilepas dari memori (sebelumnya tertahan terus)
s = patch(s, r'delete pVehicle;\s*return bufferTexture;',
          'delete pVehicle;\n        CStreaming::RemoveModelIfNoRefs(iModel); // fix: lepas model pratinjau dari memori\n        return bufferTexture;',
          'snapshot kendaraan')
s = patch(s, r'(DestroyAtomicOrClump\(reinterpret_cast<uintptr_t>\(pRwObject\)\);)\s*return bufferTexture;',
          'DestroyAtomicOrClump(reinterpret_cast<uintptr_t>(pRwObject));\n    CStreaming::RemoveModelIfNoRefs(iModel); // fix: lepas model pratinjau dari memori\n    return bufferTexture;',
          'snapshot objek')
# kalau kamera/lampu pratinjau gagal dibuat, jangan lanjut
s = patch(s, r'(RwTexture\* CSnapShotHelper::CreateObjectSnapShot\([^)]*\)\s*\{)', 
          'RwTexture* CSnapShotHelper::CreateObjectSnapShot(int iModel, uint32_t dwColor, CVector* vecRot, float fZoom)\n{\n    if (!m_camera || !m_light) return nullptr;',
          'guard objek')
s = patch(s, r'(RwTexture\* CSnapShotHelper::CreatePedSnapShot\([^)]*\)\s*\{)',
          'RwTexture* CSnapShotHelper::CreatePedSnapShot(int iModel, uint32_t dwColor, CVector* vecRot, float fZoom)\n{\n    if (!m_camera || !m_light) return nullptr;',
          'guard ped')
wr(p, s)
print('OK  pratinjau model hemat memori')

# ------------------------------------------------------------------ 3f. Catatan diagnosa lampu kendaraan (untuk ELM)
p = S + '/game/vehicle.cpp'
s = rd(p)
s = patch(s, r'(void CVehicle::UpdateDamageStatus\(uint32_t dwPanelDamage, uint32_t dwDoorDamage, uint8_t byteLightDamage\)\s*\{)',
          'void CVehicle::UpdateDamageStatus(uint32_t dwPanelDamage, uint32_t dwDoorDamage, uint8_t byteLightDamage)\n{\n'
          '\t{ static int s_n = 0; if (s_n < 300) { s_n++; FLog("UpdateDamageStatus: panel=%u pintu=%u lampu=%d", dwPanelDamage, dwDoorDamage, (int)byteLightDamage); } }',
          'log damage')
wr(p, s)
p = S + '/net/netrpc.cpp'
s = rd(p)
s = patch(s, r'pVehicle->ApplyLightState\(vehParamsEx\.byteLight\);',
          '{ static int s_n = 0; if (s_n < 300) { s_n++; FLog("VehicleParamsEx: mesin=%d lampu=%d", (int)vehParamsEx.byteEngine, (int)vehParamsEx.byteLight); } }\n'
          '\t\tpVehicle->ApplyLightState(vehParamsEx.byteLight);',
          'log paramsex')
wr(p, s)
print('OK  catatan diagnosa lampu')

# ------------------------------------------------------------------ 4. Renderer: kotak membulat + tombol kaca
p = S + '/gui/imguirenderer.h'
s = rd(p)
s = patch(s, r'(void\s+drawRect\(const ImVec2& a, const ImVec2& b, const ImColor& color, bool fill = false, float thickness = 1\.0f\);)',
          'void drawRect(const ImVec2& a, const ImVec2& b, const ImColor& color, bool fill = false, float thickness = 1.0f);\n'
          '\tvoid drawRoundedRect(const ImVec2& a, const ImVec2& b, const ImColor& color, float rounding, bool fill = false);\n'
          '\tvoid drawGlassButton(const ImVec2& a, const ImVec2& b, const ImColor& base, bool focused);',
          'renderer.h')
wr(p, s)

p = S + '/gui/imguirenderer.cpp'
s = rd(p)
new_funcs = r'''void ImGuiRenderer::drawRect(const ImVec2& a, const ImVec2& b, const ImColor& color, bool fill, float thickness)
{
	fill ? m_drawList->AddRectFilled(a, b, color) :
		m_drawList->AddRect(a, b, color, 0.0f, 15, thickness);
}

void ImGuiRenderer::drawRoundedRect(const ImVec2& a, const ImVec2& b, const ImColor& color, float rounding, bool fill)
{
	fill ? m_drawList->AddRectFilled(a, b, color, rounding) :
		m_drawList->AddRect(a, b, color, rounding);
}

// Tombol gaya "kaca gelap" dengan garis emas (tema Acropolize)
void ImGuiRenderer::drawGlassButton(const ImVec2& a, const ImVec2& b, const ImColor& base, bool focused)
{
	float r = (b.y - a.y) * 0.30f;
	float alpha = base.Value.w;
	if (alpha < 0.55f) alpha = 0.55f; // jangan terlalu transparan

	// bayangan halus
	m_drawList->AddRectFilled(ImVec2(a.x, a.y + 2.0f), ImVec2(b.x, b.y + 2.0f), ImColor(0.0f, 0.0f, 0.0f, 0.30f), r);

	if (focused)
	{
		m_drawList->AddRectFilled(a, b, ImColor(1.0f, 0.83f, 0.0f, 0.92f), r);
	}
	else
	{
		m_drawList->AddRectFilled(a, b, ImColor(0.05f, 0.055f, 0.08f, alpha), r);
		// kilau tipis di sisi atas
		m_drawList->AddRectFilled(ImVec2(a.x + r, a.y + 1.0f), ImVec2(b.x - r, a.y + 2.5f), ImColor(1.0f, 1.0f, 1.0f, 0.10f));
	}

	ImColor border = focused ? ImColor(1.0f, 0.95f, 0.55f, 1.0f) : ImColor(1.0f, 0.83f, 0.0f, 0.85f);
	m_drawList->AddRect(a, b, border, r);
	m_drawList->AddRect(a + ImVec2(1.0f, 1.0f), b - ImVec2(1.0f, 1.0f), border, r > 1.5f ? r - 1.0f : r);
}'''
s = patch(s, r'void ImGuiRenderer::drawRect\(const ImVec2& a, const ImVec2& b, const ImColor& color, bool fill, float thickness\)\s*\{.*?\n\}',
          new_funcs, 'renderer.cpp')
wr(p, s)
print('OK  renderer')

# ------------------------------------------------------------------ 5. Tombol HUD (TAB/ESC/Y/>>) dan Spawn/panah
p = S + '/gui/widgets/button.cpp'
s = rd(p)
# Cocok untuk 3 tombol: Button biasa (Spawn, panah) serta CButton dan OButton (versi HUD, memakai hudAlpha)
btn_pat = (r'renderer->drawRect\(absolutePosition\(\), absolutePosition\(\) \+ size\(\),\s*'
           r'(hudAlpha\()?focused\(\) \? m_colorFocused : m_color\)?, true\);.*?UISettings::outlineSize\(\)\);')
n = len(re.findall(btn_pat, s, re.S))
assert n == 3, 'PATCH GAGAL [button draw]: ditemukan %d, seharusnya 3' % n


def btn_repl(m):
    base = 'hudAlpha(m_color)' if m.group(1) else 'm_color'
    return ('renderer->drawGlassButton(absolutePosition(), absolutePosition() + size(), ' + base + ', focused());\n'
            '\tm_label->setColor(focused() ? ImColor(0.07f, 0.07f, 0.07f) : ImColor(1.0f, 1.0f, 1.0f));')


s = re.sub(btn_pat, btn_repl, s, flags=re.S)
wr(p, s)
print('OK  tombol HUD')

# ------------------------------------------------------------------ 6. Keyboard bawaan: transparan, input di atas
p = S + '/gui/samp_widgets/keyboard.cpp'
s = rd(p)

s = patch(s, r'void Keyboard::performLayout\(\)\s*\{.*?\n\}',
          '''void Keyboard::performLayout()
{
	// Gaya baru: tombol di bawah layar (kaca transparan), kolom input di bawah chat agar chat tetap terlihat
	float rowH = UISettings::keyboardRowHeight();
	float keysH = rowH * 5.0f;
	float parentH = (parent() && parent()->height() > 0.0f) ? parent()->height() : ImGui::GetIO().DisplaySize.y;
	float inputRelY = parentH * 0.235f - position().y;

	m_input->setFixedSize(ImVec2(width() * 0.86f, rowH));
	m_input->setPosition(ImVec2(width() * 0.07f, inputRelY));

	KeyboardLayout* layouts[5] = { m_layoutLowerENG, m_layoutUpperENG, m_layoutLowerRU, m_layoutUpperRU, m_layoutNUM };
	for (int i = 0; i < 5; i++)
	{
		layouts[i]->setFixedSize(ImVec2(width(), keysH));
		layouts[i]->setPosition(ImVec2(0.0f, height() - keysH));
	}

	Widget::performLayout();
}''', 'keyboard layout')

s = patch(s, r'void Keyboard::draw\(ImGuiRenderer\* renderer\)\s*\{.*?\n\}',
          '''void Keyboard::draw(ImGuiRenderer* renderer)
{
	// panel tombol: kaca gelap transparan + garis emas tipis
	float rad = UISettings::padding() * 0.9f;
	renderer->drawRoundedRect(absolutePosition(), absolutePosition() + size(), ImColor(0.03f, 0.04f, 0.07f, 0.50f), rad, true);
	renderer->drawRoundedRect(absolutePosition(), absolutePosition() + size(), ImColor(1.0f, 0.83f, 0.0f, 0.45f), rad, false);
	Widget::draw(renderer);
}''', 'keyboard draw')

s = patch(s, r'void KeyboardInput::draw\(ImGuiRenderer\* renderer\)\s*\{.*?\n\}',
          '''void KeyboardInput::draw(ImGuiRenderer* renderer)
{
	float font_sz = UISettings::fontSize();
	float rad = height() * 0.5f;
	renderer->drawRoundedRect(absolutePosition(), absolutePosition() + size(), ImColor(0.03f, 0.04f, 0.07f, 0.80f), rad, true);
	renderer->drawRoundedRect(absolutePosition(), absolutePosition() + size(), ImColor(1.0f, 0.83f, 0.0f, 0.85f), rad, false);

	ImVec2 textPos = absolutePosition() + ImVec2(UISettings::padding() * 1.2f, (height() - font_sz) / 2);
	if (m_caption.empty())
	{
		renderer->drawText(textPos, ImColor(1.0f, 1.0f, 1.0f, 0.35f), std::string("Ketik pesan atau /perintah..."), false, font_sz);
	}
	else
	{
		renderer->drawText(textPos, ImColor(1.0f, 1.0f, 1.0f), m_caption, false, font_sz);
	}

	// kursor berkedip di ujung teks
	if (((int)(ImGui::GetTime() * 2.0)) % 2 == 0)
	{
		ImVec2 ts = renderer->calculateTextSize(m_caption, font_sz);
		float cx = textPos.x + ts.x + 2.0f;
		renderer->drawLine(ImVec2(cx, textPos.y), ImVec2(cx, textPos.y + font_sz), ImColor(1.0f, 0.83f, 0.0f), 2.0f);
	}

	Widget::draw(renderer);
}''', 'keyboard input draw')

s = patch(s, r'if \(focused\(\)\) renderer->drawRect\(absolutePosition\(\), absolutePosition\(\) \+ size\(\), ImColor\(0xF5, 0x91, 0x32\), true\);',
          '''{
		// tombol keyboard: kapsul kaca transparan, emas saat ditekan
		float inset = UISettings::outlineSize();
		ImVec2 ka = absolutePosition() + ImVec2(inset, inset);
		ImVec2 kb = absolutePosition() + size() - ImVec2(inset, inset);
		float krad = height() * 0.22f;
		if (focused()) renderer->drawRoundedRect(ka, kb, ImColor(1.0f, 0.83f, 0.0f, 0.85f), krad, true);
		else if (m_extendedKey == ExtendedKey::SEND) renderer->drawRoundedRect(ka, kb, ImColor(1.0f, 0.83f, 0.0f, 0.80f), krad, true);
		else renderer->drawRoundedRect(ka, kb, ImColor(1.0f, 1.0f, 1.0f, m_extendedKey == ExtendedKey::NONE ? 0.10f : 0.17f), krad, true);
	}''', 'key draw')

m = re.search(r'case ExtendedKey::SEND:\s*renderer->drawTriangle\(.*?ImColor\(1\.0f, 1\.0f, 1\.0f\), true', s, re.S)
assert m, 'PATCH GAGAL [send glyph]'
seg = m.group(0).replace('ImColor(1.0f, 1.0f, 1.0f), true', 'ImColor(0.07f, 0.07f, 0.07f), true')
s = s[:m.start()] + seg + s[m.end():]
wr(p, s)
print('OK  keyboard')

p = S + '/gui/uisettings.cpp'
s = rd(p)
s = patch(s, r'ImVec2 UISettings::m_keyboardPos = ImVec2\(0\.0f, 180\.0f[^;]*\);', 'ImVec2 UISettings::m_keyboardPos = ImVec2(0.0f, 274.0f);', 'ui pos')
s = patch(s, r'ImVec2 UISettings::m_keyboardSize = ImVec2\(640\.0f, 300\.0f\);', 'ImVec2 UISettings::m_keyboardSize = ImVec2(640.0f, 206.0f);', 'ui size')
s = patch(s, r'float UISettings::m_keyboardRowHeight = 52\.0f;', 'float UISettings::m_keyboardRowHeight = 40.0f;', 'ui row')
wr(p, s)

p = S + '/gui/gui.cpp'
s = rd(p)
s = patch(s, r'if \(m_keyboard->visible\(\) && m_keyboard->contains\(pos\)\)',
          'if (m_keyboard->visible() && (m_keyboard->contains(pos) || m_keyboard->input()->contains(pos)))', 'gui touch')
wr(p, s)
print('OK  ukuran keyboard dan sentuhan')

# ------------------------------------------------------------------ 7. Launcher: keyboard bawaan jadi default untuk instalasi baru
p = M + '/java/com/samp/mobile/launcher/AcropolizeLauncherActivity.java'
with open(p, encoding='utf-8', newline='') as f:
    s = f.read()
assert s.count('androidkeyboard = true') == 1, 'PATCH GAGAL [launcher keyboard]'
s = s.replace('androidkeyboard = true', 'androidkeyboard = false')
with open(p, 'w', encoding='utf-8', newline='') as f:
    f.write(s)
pat = r'(String\[\]\[\] kv = \{\s*\{ "name", nick \})'
assert len(re.findall(pat, s)) == 1, 'PATCH GAGAL [launcher migrasi]'
s = re.sub(pat, lambda m: (
    '// Migrasi satu kali: pakai keyboard bawaan client (transparan) menggantikan keyboard sistem\n'
    '        if (!prefs.getBoolean("kb_native_v1", false)) {\n'
    '            for (int i = 0; i < lines.size(); i++) {\n'
    '                if (lines.get(i).trim().toLowerCase().startsWith("androidkeyboard")) lines.set(i, "androidkeyboard = false");\n'
    '            }\n'
    '            prefs.edit().putBoolean("kb_native_v1", true).apply();\n'
    '        }\n\n'
    '        ' + m.group(1)), s)
with open(p, 'w', encoding='utf-8', newline='') as f:
    f.write(s)
print('OK  launcher default keyboard dan migrasi')

# ------------------------------------------------------------------ 8. Bilah input keyboard Android (3 tombol pink -> emas)
D = M + '/res/drawable/'
files = {
    'acro_kb_bar.xml': '''<?xml version="1.0" encoding="utf-8"?>
<shape xmlns:android="http://schemas.android.com/apk/res/android" android:shape="rectangle">
    <corners android:radius="16dp"/>
    <solid android:color="#52FFFFFF"/>
    <stroke android:width="1.5dp" android:color="#99FFD400"/>
</shape>
''',
    'acro_kb_btn.xml': '''<?xml version="1.0" encoding="utf-8"?>
<shape xmlns:android="http://schemas.android.com/apk/res/android" android:shape="rectangle">
    <corners android:radius="12dp"/>
    <gradient android:type="linear" android:angle="0"
        android:startColor="#FFFFE14D"
        android:endColor="#FFFFB800"/>
</shape>
''',
}
for name, body in files.items():
    with open(D + name, 'w', encoding='utf-8', newline='') as f:
        f.write(body)

p = M + '/res/layout/layout_keyboard.xml'
with open(p, encoding='utf-8', newline='') as f:
    s = f.read()
assert s.count('android:background="#65FFFFFF"') == 1, 'PATCH GAGAL [layout bar]'
assert s.count('@drawable/ic_buttoncolor') == 3, 'PATCH GAGAL [layout tombol]'
assert s.count('android:textColor="#000000"') == 1, 'PATCH GAGAL [layout teks]'
assert s.count('android:textStyle="bold" />') == 3, 'PATCH GAGAL [layout bold]'
s = s.replace('android:background="#65FFFFFF"', 'android:background="@drawable/acro_kb_bar"')
s = s.replace('@drawable/ic_buttoncolor', '@drawable/acro_kb_btn')
s = s.replace('android:textStyle="bold" />', 'android:textColor="#FF111111"\n            android:textStyle="bold" />')
with open(p, 'w', encoding='utf-8', newline='') as f:
    f.write(s)
print('OK  bilah input keyboard Android')
print('SEMUA PATCH UI BERHASIL')



# ======================================================================== BAGIAN 2 (acro_fix2)
# ---------------------------------------------------------------- 1. Audio stream
p = S + '/audiostream.cpp'
s = rd(p)

# a) Jangan pernah membisukan stream hanya karena IsGamePaused() (offset memori bisa salah di 2.10 -> volume 0 terus)
s = patch(s, r'if \(pGame->IsGamePaused\(\)\)\s*\{\s*BASS_SetConfig\(5, 0\);\s*\}\s*else\s*\{\s*BASS_SetConfig\(5, 5000\);\s*\}',
          'BASS_SetConfig(5, 10000); // fix: volume stream selalu penuh (voice plugin bisa menurunkannya ke 0)',
          'audio volume')

# b) Diagnosa lengkap di samp_log.txt + pastikan device jalan
s = patch(s, r'bassStream = BASS_StreamCreateURL\(g_szAudioStreamUrl, 0, 0x940000, 0,0\);',
          'FLog("Audio: device=%d started=%d url=%s", (int)BASS_GetDevice(), (int)BASS_IsStarted(), g_szAudioStreamUrl);\n'
          '\tBASS_Start();\n'
          '\tbassStream = BASS_StreamCreateURL(g_szAudioStreamUrl, 0, 0x940000, 0,0);\n'
          '\tif (!bassStream) FLog("Audio: StreamCreateURL gagal, kode=%d", (int)BASS_ErrorGetCode());',
          'audio create log')
s = patch(s, r'if \(!bassStream\) FLog\("Stream gagal dibuka: %d", BASS_ErrorGetCode\(\)\);\s*BASS_ChannelPlay\(bassStream, 0\);',
          'if (bassStream && !BASS_ChannelPlay(bassStream, 0)) FLog("Audio: ChannelPlay gagal, kode=%d", (int)BASS_ErrorGetCode());\n'
          '\telse if (bassStream) FLog("Audio: stream berjalan");',
          'audio play log')
wr(p, s)
print('OK  audio stream')

# ---------------------------------------------------------------- 2. Keyboard: kotak keyboard mencakup kolom input
p = S + '/gui/samp_widgets/keyboard.cpp'
s = rd(p)

s = patch(s, r'void Keyboard::performLayout\(\)\s*\{.*?\n\}',
          '''void Keyboard::performLayout()
{
	// Kotak keyboard SEKARANG mencakup kolom input + tombol, jadi sentuhan di kolom input
	// tidak dianggap "di luar keyboard" (dulu itu memanggil hide() dan tombol << >> / mati).
	float rowH = UISettings::keyboardRowHeight();
	float keysH = rowH * 5.0f;
	float parentH = (parent() && parent()->height() > 0.0f) ? parent()->height() : ImGui::GetIO().DisplaySize.y;
	float top = parentH * 0.235f;
	float totalH = parentH - top;
	if (totalH < keysH + rowH) totalH = keysH + rowH;

	setPosition(ImVec2(position().x, parentH - totalH));
	setFixedSize(ImVec2(width(), totalH));

	m_input->setFixedSize(ImVec2(width() * 0.86f, rowH));
	m_input->setPosition(ImVec2(width() * 0.07f, 0.0f));

	KeyboardLayout* layouts[5] = { m_layoutLowerENG, m_layoutUpperENG, m_layoutLowerRU, m_layoutUpperRU, m_layoutNUM };
	for (int i = 0; i < 5; i++)
	{
		layouts[i]->setFixedSize(ImVec2(width(), keysH));
		layouts[i]->setPosition(ImVec2(0.0f, totalH - keysH));
	}

	Widget::performLayout();
}''', 'kb layout v2')

s = patch(s, r'void Keyboard::draw\(ImGuiRenderer\* renderer\)\s*\{.*?\n\}',
          '''void Keyboard::draw(ImGuiRenderer* renderer)
{
	// panel kaca hanya di area tombol (area di atasnya tetap transparan agar chat terlihat)
	float keysH = UISettings::keyboardRowHeight() * 5.0f;
	float rad = UISettings::padding() * 0.9f;
	ImVec2 a = absolutePosition() + ImVec2(0.0f, height() - keysH);
	ImVec2 b = absolutePosition() + size();
	renderer->drawRoundedRect(a, b, ImColor(0.03f, 0.04f, 0.07f, 0.50f), rad, true);
	renderer->drawRoundedRect(a, b, ImColor(1.0f, 0.83f, 0.0f, 0.45f), rad, false);
	Widget::draw(renderer);
}''', 'kb draw v2')

# ---------------------------------------------------------------- 3. Hapus tombol RUS (sisakan 123 dan ENG)
s = patch(s, r'[ \t]*m_rows\[3\]->addKey\(ExtendedKey::LANG_RU\);[ \t]*\r?\n', '', 'hapus RUS', count=5)
# spasi dilebarkan supaya baris bawah tetap penuh
s = patch(s, r'addKey\(ExtendedKey::SPACE\)->setFixedSize\(ImVec2\(keySize\.x \* 3, 0\.0f\)\)',
          'addKey(ExtendedKey::SPACE)->setFixedSize(ImVec2(keySize.x * 4, 0.0f))', 'lebar spasi', count=4)
wr(p, s)
print('OK  keyboard (input bisa diklik, RUS dihapus)')
# ---------------------------------------------------------------- 4. Copy-paste: tombol "Tempel" di kolom input keyboard native
# getClipboardText() sudah ada di NvEventQueueActivity.java, tinggal dipanggil dari native lewat JNI
p = S + '/java/jniutil.h'
s = rd(p)
s = patch(s, r'jmethodID s_hideEditObject;', 'jmethodID s_hideEditObject;\n\tjmethodID s_getClipboard;', 'jni header')
wr(p, s)

p = S + '/java/jniutil.cpp'
s = rd(p)
s = patch(s, r's_hideEditObject = env->GetMethodID\(clas, "hideEditObject", "\(\)V"\);',
          's_hideEditObject = env->GetMethodID(clas, "hideEditObject", "()V");\n'
          '    s_getClipboard = env->GetMethodID(clas, "getClipboardText", "()[B");\n'
          '    if (env->ExceptionCheck()) env->ExceptionClear();', 'jni ctor')
CLIP_FN = '''
const char* CJavaWrapper::GetClipboardString()
{
    static std::string s_clip;
    s_clip.clear();

    JNIEnv* p = nullptr;
    javaVM->GetEnv((void**)&p, JNI_VERSION_1_6);
    if (!p || !s_getClipboard) return s_clip.c_str();

    jbyteArray arr = (jbyteArray)p->CallObjectMethod(activity, s_getClipboard);
    if (p->ExceptionCheck()) { p->ExceptionClear(); return s_clip.c_str(); }
    if (!arr) return s_clip.c_str();

    jsize len = p->GetArrayLength(arr);
    jbyte* e = p->GetByteArrayElements(arr, nullptr);
    if (e)
    {
        s_clip.assign((const char*)e, (size_t)len);
        p->ReleaseByteArrayElements(arr, e, JNI_ABORT);
    }
    p->DeleteLocalRef(arr);
    return s_clip.c_str();
}
'''
s = s.rstrip() + '\n' + CLIP_FN
wr(p, s)

p = S + '/gui/samp_widgets/keyboard.h'
s = rd(p)
s = patch(s, r'Button\* m_buttonTub;', 'Button* m_buttonTub;\n\tButton* m_buttonPaste;', 'kb header')
wr(p, s)

PASTE_CTOR = '''m_buttonTub = new Button("/", UISettings::fontSize());
	this->addChild(m_buttonTub);
	m_buttonPaste = new Button("Tempel", UISettings::fontSize());
	this->addChild(m_buttonPaste);
	m_buttonPaste->setCallback([]()
	{
		// tempel isi clipboard Android ke kolom input (satu baris, maks 255 karakter)
		std::string t = pJavaWrapper ? std::string(pJavaWrapper->GetClipboardString()) : std::string();
		for (auto& c : t) if (c == '\\r' || c == '\\n' || c == '\\t') c = ' ';
		size_t b = t.find_first_not_of(' ');
		if (b == std::string::npos) return;
		t = t.substr(b, t.find_last_not_of(' ') - b + 1);
		std::string cur = pUI->keyboard()->input()->inputString();
		if (cur.size() >= 255) return;
		if (cur.size() + t.size() > 255) t = t.substr(0, 255 - cur.size());
		pUI->keyboard()->input()->setInputString(cur + t);
	});
	m_buttonPaste->setVisible(true);'''
PASTE_LAYOUT = '''m_buttonNext->setPosition(
			ImVec2(width() - (m_buttonNext->width() + UISettings::padding()),
				   (height() - m_buttonNext->height()) / 2));
	m_buttonPaste->setPosition(
			ImVec2(m_buttonTub->position().x - (m_buttonPaste->width() + UISettings::padding()),
				   (height() - m_buttonPaste->height()) / 2));'''
p = S + '/gui/samp_widgets/keyboard.cpp'
s = rd(p)
s = patch(s, r'm_buttonTub = new Button\("/", UISettings::fontSize\(\)\);\s*this->addChild\(m_buttonTub\);', PASTE_CTOR, 'kb ctor paste')
s = patch(s, r'm_buttonNext->setPosition\(\s*ImVec2\(width\(\) - \(m_buttonNext->width\(\) \+ UISettings::padding\(\)\),\s*\(height\(\) - m_buttonNext->height\(\)\) / 2\)\);', PASTE_LAYOUT, 'kb layout paste')
wr(p, s)
print('OK  copy-paste (tombol Tempel)')

# ---------------------------------------------------------------- 5. Kunci analog/tombol game sebelum benar-benar spawn
p = S + '/net/localplayer.h'
s = rd(p)
s = patch(s, r'void DisableSurf\(\) \{ m_surfData\.bIsActive = false; \}',
          'void DisableSurf() { m_surfData.bIsActive = false; }\n\tbool IsSpawnedForInput() const { return m_bIsActive; }', 'lp accessor')
wr(p, s)

p = S + '/net/textdrawpool.h'
s = rd(p)
s = patch(s, r'bool GetState\(\) \{\s*return m_bSelectState;\s*\}',
          'bool GetState() {\n        return m_bSelectState;\n    }\n\n'
          '    bool HasAnyTextDraw() const {\n'
          '        for (int i = 0; i < MAX_TEXT_DRAWS; i++)\n'
          '            if (m_bSlotState[i] && m_pTextDraw[i]) return true;\n'
          '        return false;\n'
          '    }', 'tdpool any')
wr(p, s)

LOCK = '''
		// fix: selama BELUM spawn dan masih ada textdraw server -> analog dan tombol game dikunci.
		// Sentuhan hanya diteruskan ke textdraw (supaya tombol Spawn/pilih karakter bisa ditekan).
		if (pNetGame && pNetGame->GetGameState() == GAMESTATE_CONNECTED &&
			pNetGame->GetTextDrawPool() && pNetGame->GetPlayerPool() &&
			pNetGame->GetPlayerPool()->GetLocalPlayer() &&
			!pNetGame->GetPlayerPool()->GetLocalPlayer()->IsSpawnedForInput() &&
			pNetGame->GetTextDrawPool()->HasAnyTextDraw())
		{
			if (!(pUI->keyboard()->visible() || pUI->dialog()->visible()))
				pNetGame->GetTextDrawPool()->onTouchEvent(type, num, posX, posY);
			return AND_TouchEvent(1, num, 0, 0);
		}
'''
p = S + '/game/hooks.cpp'
s = rd(p)
anchor = r'(TouchType::pop\);\s*break;\s*\}\s*)(\s*if \(pUI->keyboard\(\)->visible\(\) \|\| pUI->dialog\(\)->visible\(\)\) \{)'
n = len(re.findall(anchor, s, re.S))
assert n == 1, 'PATCH GAGAL [hook lock]: ditemukan %d' % n
s = re.sub(anchor, lambda m: m.group(1) + LOCK + m.group(2), s, count=1, flags=re.S)
wr(p, s)
print('OK  kunci analog sebelum spawn')
print('SEMUA PATCH TAHAP 5 BERHASIL')



# ======================================================================== BAGIAN 3 (acro_fix3)
# ------------------------------------------------------------ 1. Kunci + sembunyikan kontrol bawaan GTA
p = S + '/game/hooks.cpp'
s = rd(p)

HELPER = '''// fix tahap 6: true = layar server (pilih karakter/spawn/SelectTextDraw) sedang aktif,
// analog dan tombol bawaan GTA harus disembunyikan dan tidak menerima sentuhan.
static bool AcroTouchControlsLocked()
{
	if (!pNetGame || pNetGame->GetGameState() != GAMESTATE_CONNECTED) return false;
	CTextDrawPool* pTD = pNetGame->GetTextDrawPool();
	if (!pTD) return false;
	if (pTD->GetState()) return true; // server memanggil SelectTextDraw
	CPlayerPool* pPP = pNetGame->GetPlayerPool();
	if (!pPP || !pPP->GetLocalPlayer()) return false;
	return !pPP->GetLocalPlayer()->IsSpawnedForInput() && pTD->HasAnyTextDraw();
}

void Render2dStuff()'''
s = patch(s, r'void Render2dStuff\(\)', HELPER, 'hooks helper')

s = patch(s,
          r'\(\(void\(\*\)\(bool\) \)\(g_libGTASA \+ \(VER_x32 \? 0x002B0BD8 \+ 1 : 0x36FB00\)\) \)\(false\); // CTouchInterface::DrawAll',
          'if (!AcroTouchControlsLocked()) // fix: sembunyikan analog/tombol bawaan saat layar pilih karakter\n'
          '        ((void(*)(bool) )(g_libGTASA + (VER_x32 ? 0x002B0BD8 + 1 : 0x36FB00)) )(false); // CTouchInterface::DrawAll',
          'hide DrawAll')

s = patch(s,
          r'if \(pNetGame && pNetGame->GetGameState\(\) == GAMESTATE_CONNECTED &&\s*pNetGame->GetTextDrawPool\(\) && pNetGame->GetPlayerPool\(\) &&.*?HasAnyTextDraw\(\)\)',
          'if (AcroTouchControlsLocked())', 'touch lock cond')
wr(p, s)
print('OK  kunci + sembunyikan kontrol bawaan')

# ------------------------------------------------------------ 2. Toleransi sentuh textdraw + log
p = S + '/net/textdrawpool.cpp'
s = rd(p)
s = patch(s, r'if \(!IsPointInRect\(x, y, &pTextDraw->m_rectArea\)\)\s*continue;',
          '''{
            // fix: toleransi 24 px supaya tombol Spawn/pilih karakter tidak harus tepat sasaran
            CRect rr = pTextDraw->m_rectArea;
            const float slop = 24.0f;
            rr.left -= slop; rr.bottom -= slop; rr.right += slop; rr.top += slop;
            if (!IsPointInRect(x, y, &rr))
                continue;
        }''', 'td slop')
s = patch(s, r'return false; // fix: mode pilih textdraw, jangan teruskan sentuhan ke analog',
          'if (type == TOUCH_POP) FLog("TD tidak kena tombol: x=%d y=%d", x, y);\n'
          '    return false; // fix: mode pilih textdraw, jangan teruskan sentuhan ke analog',
          'td miss log')
s = patch(s, r'm_wClickedTextDrawID = i;\s*pUI->PushToBufferedQueueTextDrawPressed\(\(uint16_t\)i\);',
          'm_wClickedTextDrawID = i;\n'
          '                FLog("TD diklik: id=%d x=%d y=%d", (int)i, x, y);\n'
          '                pUI->PushToBufferedQueueTextDrawPressed((uint16_t)i);',
          'td hit log')
wr(p, s)
print('OK  toleransi sentuh textdraw')

# ------------------------------------------------------------ 3. Ikon clipboard + input transparan
p = S + '/gui/samp_widgets/keyboard.cpp'
s = rd(p)

ICON_CLASS = '''/* Tombol tempel berbentuk ikon clipboard (tanpa teks) */
class PasteIconButton : public Button
{
public:
	PasteIconButton(float font_size) : Button("MM", font_size) {}

	virtual void draw(ImGuiRenderer* renderer) override
	{
		ImVec2 a = absolutePosition();
		ImVec2 sz = size();
		renderer->drawGlassButton(a, ImVec2(a.x + sz.x, a.y + sz.y), UISettings::buttonColor(), focused());

		ImColor ic = focused() ? ImColor(0.07f, 0.07f, 0.07f) : ImColor(1.0f, 1.0f, 1.0f);
		float s = (sz.x < sz.y ? sz.x : sz.y) * 0.5f;
		float cx = a.x + sz.x * 0.5f;
		float cy = a.y + sz.y * 0.5f;
		float x0 = cx - s * 0.55f, x1 = cx + s * 0.55f;
		float y0 = cy - s * 0.55f, y1 = cy + s * 0.75f;

		renderer->drawRoundedRect(ImVec2(x0, y0), ImVec2(x1, y1), ic, s * 0.12f, false);
		renderer->drawRoundedRect(ImVec2(cx - s * 0.32f, y0 - s * 0.18f), ImVec2(cx + s * 0.32f, y0 + s * 0.16f), ic, s * 0.08f, true);
		renderer->drawLine(ImVec2(x0 + s * 0.3f, cy + s * 0.02f), ImVec2(x1 - s * 0.3f, cy + s * 0.02f), ic, 2.0f);
		renderer->drawLine(ImVec2(x0 + s * 0.3f, cy + s * 0.40f), ImVec2(x1 - s * 0.3f, cy + s * 0.40f), ic, 2.0f);
	}
};

KeyboardInput::KeyboardInput()'''
s = patch(s, r'KeyboardInput::KeyboardInput\(\)', ICON_CLASS, 'icon class')
s = patch(s, r'm_buttonPaste = new Button\("Tempel", UISettings::fontSize\(\)\);',
          'm_buttonPaste = new PasteIconButton(UISettings::fontSize());', 'icon ctor')

s = patch(s,
          r'ImColor\(0\.03f, 0\.04f, 0\.07f, 0\.80f\), rad, true\);\s*renderer->drawRoundedRect\(absolutePosition\(\), absolutePosition\(\) \+ size\(\), ImColor\(1\.0f, 0\.83f, 0\.0f, 0\.85f\), rad, false\);',
          'ImColor(0.03f, 0.04f, 0.07f, 0.35f), rad, true);\n'
          '\trenderer->drawRoundedRect(absolutePosition(), absolutePosition() + size(), ImColor(1.0f, 0.83f, 0.0f, 0.55f), rad, false);',
          'input transparan')
wr(p, s)
print('OK  ikon clipboard + input transparan')

# ------------------------------------------------------------ 4. Sentuh di luar keyboard = tutup
p = S + '/gui/gui.cpp'
s = rd(p)
OUTSIDE = '''m_dialog->touchEvent(pos, type);
		return;
	}

	if (m_keyboard->visible())
	{
		// fix: sentuh di luar area keyboard -> tutup keyboard tanpa mengirim.
		// Hanya kalau sentuhan MULAI di luar (geser keluar dari tombol tidak menutup).
		static bool s_pushOutside = false;
		if (type == TouchType::push) s_pushOutside = true;
		else if (type == TouchType::pop)
		{
			if (s_pushOutside) m_keyboard->hide();
			s_pushOutside = false;
		}
		return;
	}'''
s = patch(s, r'm_dialog->touchEvent\(pos, type\);\s*return;\s*\}', OUTSIDE, 'touch luar keyboard')
wr(p, s)
print('OK  sentuh di luar menutup keyboard')

# ------------------------------------------------------------ 5. Ikon AFK lebih lambat
p = S + '/net/remoteplayer.cpp'
s = rd(p)
# jalan kaki: dulu AFK setelah 1,5 dtk tanpa paket sync (animasi repair tidak mengirim sync -> ikon palsu)
s = patch(s, r'if \(\(GetTickCount\(\) - m_dwLastRecvTick\) > 1500\) \{\s*m_bIsAFK = true;\s*\}',
          'if ((GetTickCount() - m_dwLastRecvTick) > 8000) { // fix: AFK baru setelah 8 dtk (dulu 1,5 dtk)\n'
          '\t\t\t\tm_bIsAFK = true;\n\t\t\t}', 'afk onfoot')
# berhenti bergerak tetap setelah 3 dtk tanpa paket, tidak lagi bergantung pada flag AFK
s = patch(s, r'if \(m_bIsAFK && \(\(GetTickCount\(\) - m_dwLastRecvTick\) > 3000\)\)',
          'if ((GetTickCount() - m_dwLastRecvTick) > 3000)', 'afk stop move')
# dalam kendaraan
s = patch(s, r'if \(\(GetTickCount\(\) - m_dwLastRecvTick\) > 1500\)\s*m_bIsAFK = true;',
          'if ((GetTickCount() - m_dwLastRecvTick) > 8000)\n\t\t\t\t\t\tm_bIsAFK = true;', 'afk incar moving')
m = list(re.finditer(r'(else if \(!m_bIsAFK\)\s*\{\s*)if \(\(GetTickCount\(\) - m_dwLastRecvTick\) > 3000\)', s, re.S))
assert len(m) == 1, 'PATCH GAGAL [afk incar idle]: ditemukan %d, seharusnya 1' % len(m)
s = s[:m[0].start()] + m[0].group(1) + 'if ((GetTickCount() - m_dwLastRecvTick) > 8000)' + s[m[0].end():]
wr(p, s)
print('OK  ambang AFK 8 detik')
print('SEMUA PATCH TAHAP 6 BERHASIL')



# ======================================================================== BAGIAN 4 (acro_fix4)
# ------------------------------------------------------------ 1. Mod kendaraan: ANTRE, terapkan aman di game thread
# Penyebab crash lama: AddComponent dipanggil langsung di dalam RPC saat kendaraan dibuat (model komponen dimuat
# sambil game thread berjalan, objek RW kendaraan belum siap, atau kendaraan berada di interior lain).
# Sekarang mod disimpan dulu, lalu dipasang 1 komponen per giliran oleh CVehiclePool::Process (game thread),
# hanya bila kendaraan siap, interior sama dengan pemain, dan model komponen sudah termuat (tanpa memblokir).
# Penjaga crash: bila game mati saat memasang komponen X, X masuk modblock.txt sehingga tidak crash berulang.
p = S + '/net/vehiclepool.h'
s = rd(p)
PH = """uint32_t		m_dwLastUndrivenProcessTick[MAX_VEHICLES];

public:
	struct PendingMod {
		bool active; uint32_t tickStart; uint32_t tickNext; uint8_t interior;
		uint8_t nComps; uint8_t next; int16_t comps[14];
		uint8_t paint; int body1; int body2; bool colorDone;
	};
	PendingMod m_pendingMod[MAX_VEHICLES];
	void ProcessPendingMods(uint32_t dwTick);"""
s = patch(s, r'uint32_t\s+m_dwLastUndrivenProcessTick\[MAX_VEHICLES\];', PH, 'pool.h pending')
wr(p, s)

p = S + '/net/vehiclepool.cpp'
s = rd(p)
MODS = """m_pVehicles[new_veh->VehicleID]->SetHealth(new_veh->fHealth);

    // fix: mod (velg, NOS, dll), paintjob dan warna body diantre, dipasang aman oleh ProcessPendingMods
    {
        PendingMod& pm = m_pendingMod[new_veh->VehicleID];
        memset(&pm, 0, sizeof(pm));
        for (int i = 0; i < 14; i++)
            if (new_veh->byteModSlots[i]) pm.comps[pm.nComps++] = (int16_t)(new_veh->byteModSlots[i] + 999);
        pm.paint = new_veh->bytePaintJob;
        pm.body1 = new_veh->iBodyColor1;
        pm.body2 = new_veh->iBodyColor2;
        pm.interior = new_veh->byteInterior;
        pm.tickStart = GetTickCount();
        pm.tickNext = pm.tickStart + 1200;
        pm.active = (pm.nComps || pm.paint || pm.body1 != -1 || pm.body2 != -1);
    }"""
s = patch(s, r'm_pVehicles\[new_veh->VehicleID\]->SetHealth\(new_veh->fHealth\);', MODS, 'vehicle mods')
s = patch_keep(s, r'(bool CVehiclePool::Delete\(VEHICLEID VehicleID\)\s*\{\s*if\(!GetSlotState\(VehicleID\) \|\| !m_pVehicles\[VehicleID\]\)\s*return false;)',
               lambda m: m.group(1) + '\n\n    m_pendingMod[VehicleID].active = false;', 'pool Delete')
PROC = """
// fix: pasang mod kendaraan secara aman (dipanggil dari Process = game thread)
static std::set<int> s_blockedComps;
static bool s_modGuardInit = false;
static void ModGuardPath(char* out, const char* name) { sprintf(out, "%sSAMP/%s", g_pszStorage, name); }

void CVehiclePool::ProcessPendingMods(uint32_t dwTick)
{
    char path[256];
    if (!s_modGuardInit)
    {
        s_modGuardInit = true;
        ModGuardPath(path, "modblock.txt");
        if (FILE* f = fopen(path, "r")) { int id; while (fscanf(f, "%d", &id) == 1) s_blockedComps.insert(id); fclose(f); }
        ModGuardPath(path, "modguard.txt");
        if (FILE* f = fopen(path, "r"))
        {
            int id = 0;
            if (fscanf(f, "%d", &id) == 1 && id > 0)
            {
                s_blockedComps.insert(id);
                char bp[256]; ModGuardPath(bp, "modblock.txt");
                if (FILE* o = fopen(bp, "a")) { fprintf(o, "%d\\n", id); fclose(o); }
                FLog("Mod kendaraan: komponen %d diblokir karena run sebelumnya crash saat memasangnya", id);
            }
            fclose(f);
            remove(path);
        }
    }

    if (!pGame || !pGame->FindPlayerPed()) return;
    int budget = 1;
    for (VEHICLEID id = 0; id < MAX_VEHICLES && budget > 0; id++)
    {
        PendingMod& pm = m_pendingMod[id];
        if (!pm.active) continue;
        CVehicle* pVeh = m_pVehicles[id];
        if (!pVeh || !m_bVehicleSlotState[id] || !pVeh->m_pVehicle) { pm.active = false; continue; }
        if (dwTick < pm.tickNext) continue;
        if (dwTick - pm.tickStart > 20000) { pm.active = false; FLog("Mod kendaraan %d: dibatalkan (timeout)", (int)id); continue; }
        if (pGame->GetActiveInterior() != pm.interior) { pm.tickNext = dwTick + 500; continue; }
        if (!pVeh->m_pVehicle->m_pRwObject || !GamePool_Vehicle_GetAt(pVeh->m_dwGTAId)) { pm.tickNext = dwTick + 300; continue; }

        if (pm.next < pm.nComps)
        {
            int comp = pm.comps[pm.next];
            if (s_blockedComps.count(comp)) { pm.next++; continue; }
            if (!CStreaming::GetInfo(comp).IsLoaded())
            {
                CStreaming::RequestModel(comp, STREAMING_GAME_REQUIRED | STREAMING_KEEP_IN_MEMORY);
                CStreaming::LoadAllRequestedModels(false);
                pm.tickNext = dwTick + 150;
                if (dwTick - pm.tickStart > 15000) pm.next++;
                continue;
            }
            ModGuardPath(path, "modguard.txt");
            if (FILE* f = fopen(path, "w")) { fprintf(f, "%d\\n", comp); fflush(f); fclose(f); }
            try { pVeh->AddComponent(comp); } catch (...) { FLog("Mod kendaraan gagal: veh=%d mod=%d", (int)id, comp); }
            remove(path);
            pm.next++;
            pm.tickNext = dwTick + 120;
            budget--;
            continue;
        }
        if (pm.paint) { pVeh->SetPaintJob(pm.paint - 1); pm.paint = 0; }
        if (!pm.colorDone && (pm.body1 != -1 || pm.body2 != -1))
        {
            pVeh->SetColor((uint8_t)(pm.body1 != -1 ? pm.body1 : 0), (uint8_t)(pm.body2 != -1 ? pm.body2 : 0));
            pm.colorDone = true;
        }
        FLog("Kendaraan %d: mod diterapkan (%d komponen)", (int)id, (int)pm.nComps);
        pm.active = false;
    }
}

void CVehiclePool::Process()
{
    ProcessPendingMods(GetTickCount());"""
s = patch(s, r'\nvoid CVehiclePool::Process\(\)\s*\{', PROC, 'Process hook')
if '#include <set>' not in s:
    s = s.replace('#include "vehiclepool.h"', '#include "vehiclepool.h"\n#include "../game/Streaming.h"\n#include "../game/util.h"', 1)
    s = '#include <set>\n#include <cstdio>\n' + s
wr(p, s)
print('OK  mod kendaraan (antrean aman + penjaga crash)')

# ------------------------------------------------------------ 1b. AKAR crash mod: variabel output script 32-bit
# ScriptCommand(..."v") menulis uintptr (8 byte di arm64) ke alamat variabel. AddComponent memakai uint32_t (4 byte)
# -> stack canary rusak -> __stack_chk_fail -> abort (terbukti dari offset libsamp 0x147e28 / 0x182ea0 = AddComponent).
p = S + '/game/vehicle.cpp'
s = rd(p)
s = patch(s, r'uint32_t dwRet;(\s*ScriptCommand\(&add_car_component)', 'uintptr dwRet = 0;\\1'.replace('\\\\','\\'), 'AddComponent dwRet') if False else \
    patch_keep(s, r'uint32_t dwRet;(\s*ScriptCommand\(&add_car_component)', lambda m: 'uintptr dwRet = 0;' + m.group(1), 'AddComponent dwRet')
wr(p, s)
print('OK  AddComponent: variabel output 8 byte')

# ------------------------------------------------------------ 2. Senjata: tangan kosong
p = S + '/game/Entity/CPedGTA.cpp'
s = rd(p)
s = patch_keep(s, r'(void CPedGTA::GiveWeapon\(int iWeaponID, int iAmmo\)\s*\{)',
               lambda m: m.group(1) + '''
    if (iWeaponID == 0)
    {
        // fix tahap 7: tangan kosong -> lepaskan senjata yang sedang dipegang.
        // Dulu id 0 tidak punya model sehingga fungsi keluar tanpa efek dan senjata lama tetap terpegang/menembak.
        CHook::CallFunction<void>(g_libGTASA + (VER_x32 ? 0x004A521C + 1 : 0x59B86C), this, 0); // CPed::SetCurrentWeapon
        return;
    }
''', 'giveweapon fist')
wr(p, s)
print('OK  senjata: tangan kosong')

# ------------------------------------------------------------ 3. Heartbeat sync jalan kaki
p = S + '/net/localplayer.cpp'
s = rd(p)
s = patch(s, r'if \(/\*\(GetTickCount\(\) - m_dwLastUpdateOnFootData\) > 500 \|\| \*/memcmp\(&m_ofSync, &ofSync, sizeof\(ONFOOT_SYNC_DATA\)\)\)',
          'if ((GetTickCount() - m_dwLastUpdateOnFootData) > 700 || memcmp(&m_ofSync, &ofSync, sizeof(ONFOOT_SYNC_DATA))) // fix: kirim ulang saat diam, kalau tidak PC menganggap AFK',
          'onfoot heartbeat')
wr(p, s)
print('OK  heartbeat sync jalan kaki (anti-AFK palsu di PC)')

# ------------------------------------------------------------ 4. Textdraw: pilih kandidat dengan luas terkecil
p = S + '/net/textdrawpool.cpp'
s = rd(p)
NEW_TOUCH = '''bool CTextDrawPool::onTouchEvent(int type, bool multi, int x, int y)
{
    if (!m_bSelectState)
        return true;

    m_wClickedTextDrawID = 0xFFFF;

    // fix tahap 7: dari semua textdraw selectable yang tersentuh, ambil yang LUASNYA PALING KECIL.
    // Server sering memasang textdraw selectable transparan selebar layar (id tinggi) untuk menangkap klik di luar.
    // Dulu textdraw itu selalu menang sehingga tombol Spawn / pilih karakter tidak pernah menerima sentuhan.
    int best = -1;
    float bestArea = 3.4e38f;
    int candidates = 0;

    for (int i = MAX_TEXT_DRAWS - 1; i >= 0; i--)
    {
        if (!m_bSlotState[i] || !m_pTextDraw[i])
            continue;

        CTextDraw* pTextDraw = m_pTextDraw[i];
        pTextDraw->m_bHovered = false;
        pTextDraw->m_dwHoverColor = 0;

        if (!pTextDraw->m_TextDrawData.byteSelectable)
            continue;

        CRect rr = pTextDraw->m_rectArea;
        float w = rr.right - rr.left;
        float h = rr.top - rr.bottom;
        const float slop = 24.0f; // toleransi sentuh
        rr.left -= slop; rr.bottom -= slop; rr.right += slop; rr.top += slop;
        if (!IsPointInRect(x, y, &rr))
            continue;

        candidates++;
        float area = (w > 0.0f ? w : 0.0f) * (h > 0.0f ? h : 0.0f);
        if (area < bestArea)
        {
            bestArea = area;
            best = i;
        }
    }

    if (best < 0)
    {
        if (type == TOUCH_POP) FLog("TD tidak kena tombol: x=%d y=%d", x, y);
        return false; // mode pilih textdraw, jangan teruskan sentuhan ke analog
    }

    CTextDraw* pHit = m_pTextDraw[best];
    switch (type)
    {
        case TOUCH_PUSH:
        case TOUCH_MOVE:
            pHit->m_bHovered = true;
            pHit->m_dwHoverColor = m_dwHoverColor;
            break;

        case TOUCH_POP:
            m_wClickedTextDrawID = (uint16_t)best;
            FLog("TD diklik: id=%d x=%d y=%d kandidat=%d", best, x, y, candidates);
            pUI->PushToBufferedQueueTextDrawPressed((uint16_t)best);
            pHit->m_bHovered = false;
            pHit->m_dwHoverColor = 0;
            break;
    }
    return false;
}
'''
s = patch(s, r'bool CTextDrawPool::onTouchEvent\(int type, bool multi, int x, int y\)\n\{.*?\n\}\n', NEW_TOUCH, 'td smallest area')
wr(p, s)
print('OK  textdraw: pilih area terkecil')

# ------------------------------------------------------------ 5. Kunci juga saat server membekukan pemain
p = S + '/net/scriptrpc.cpp'
s = rd(p)
s = patch(s, r'// 0\.3\.7\s*void ScrTogglePlayerControllable\(RPCParameters\* rpcParams\)',
          '// fix tahap 7: status bekukan dari server (dipakai untuk menyembunyikan/mengunci analog)\n'
          'bool g_bAcroServerFrozen = false;\n\n'
          '// 0.3.7\nvoid ScrTogglePlayerControllable(RPCParameters* rpcParams)', 'frozen global')
s = patch(s, r'(bsData\.Read\(byteControllable\);\s*)pGame->FindPlayerPed\(\)->TogglePlayerControllable\(byteControllable\);',
          'bsData.Read(byteControllable);\n\tg_bAcroServerFrozen = (byteControllable == 0);\n\n\tpGame->FindPlayerPed()->TogglePlayerControllable(byteControllable);',
          'frozen set')
wr(p, s)

p = S + '/game/hooks.cpp'
s = rd(p)
NEW_HELPER = '''extern bool g_bAcroServerFrozen;
static bool AcroTouchControlsLocked()
{
	static int s_last = -1;
	bool locked = false;
	const char* why = "normal";

	if (pNetGame && pNetGame->GetGameState() == GAMESTATE_CONNECTED)
	{
		CTextDrawPool* pTD = pNetGame->GetTextDrawPool();
		CPlayerPool* pPP = pNetGame->GetPlayerPool();
		if (g_bAcroServerFrozen) { locked = true; why = "server membekukan pemain"; }
		else if (pTD && pTD->GetState()) { locked = true; why = "SelectTextDraw aktif"; }
		else if (pTD && pPP && pPP->GetLocalPlayer() &&
				 !pPP->GetLocalPlayer()->IsSpawnedForInput() && pTD->HasAnyTextDraw()) { locked = true; why = "belum spawn"; }
	}

	if ((int)locked != s_last)
	{
		s_last = (int)locked;
		FLog("Kontrol game: %s (%s)", locked ? "DIKUNCI" : "dibuka", why);
	}
	return locked;
}
'''
s = patch(s, r'static bool AcroTouchControlsLocked\(\)\n\{.*?\n\}\n', NEW_HELPER, 'locked helper v2')
wr(p, s)
print('OK  kunci saat server membekukan pemain')

# ------------------------------------------------------------ 6. Widget bawaan GTA: penumpang + tinju
p = S + '/game/Widgets/WidgetGta.cpp'
s = rd(p)
REGISTRY = '''CWidgetGta* m_pWidgets[WidgetIDs::NUM_WIDGETS];

// fix tahap 7: daftar semua widget bawaan GTA berdasarkan nama (untuk menyembunyikan sesuai situasi)
struct AcroWidgetEntry { CWidgetGta* w; char name[24]; };
static AcroWidgetEntry g_acroWidgets[160];
static int g_acroWidgetCount = 0;

static void AcroRegisterWidget(const char* name, CWidgetGta* w)
{
    if (!name || !w || g_acroWidgetCount >= 160) return;
    g_acroWidgets[g_acroWidgetCount].w = w;
    strncpy(g_acroWidgets[g_acroWidgetCount].name, name, 23);
    g_acroWidgets[g_acroWidgetCount].name[23] = 0;
    g_acroWidgetCount++;
}

static bool AcroShouldHideWidget(CWidgetGta* w)
{
    if (!w || !pGame) return false;

    const char* n = nullptr;
    for (int i = 0; i < g_acroWidgetCount; i++)
        if (g_acroWidgets[i].w == w) { n = g_acroWidgets[i].name; break; }
    if (!n) return false;

    CPlayerPed* pPed = pGame->FindPlayerPed();
    if (!pPed || !pPed->m_pPed) return false;
    if (!pPed->IsInVehicle()) return false;

    // di dalam kendaraan: tombol tinju tidak dipakai
    if (!strcmp(n, "punch")) return true;

    // penumpang: tidak ikut menyetir
    if (pPed->m_pPed->IsAPassenger())
    {
        if (!strcmp(n, "hud_left") || !strcmp(n, "hud_right") ||
            !strcmp(n, "accelerate") || !strcmp(n, "brake") ||
            !strcmp(n, "handbrake") || !strcmp(n, "horn"))
        {
            static bool s_logged = false;
            if (!s_logged) { s_logged = true; FLog("Widget penumpang disembunyikan (contoh: %s)", n); }
            return true;
        }
    }
    return false;
}'''
s = patch(s, r'CWidgetGta\* m_pWidgets\[WidgetIDs::NUM_WIDGETS\];', REGISTRY, 'widget registry')
s = patch(s, r'void SetWidgetFromName\(const char\* name, CWidgetGta\* pWidget\)\s*\{',
          'void SetWidgetFromName(const char* name, CWidgetGta* pWidget)\n{\n    AcroRegisterWidget(name, pWidget);', 'register in ctor hook')
s = patch(s, r'eWidgetState ProcessFixedWidget\(CWidgetGta\* pWidget\)\s*\{',
          'eWidgetState ProcessFixedWidget(CWidgetGta* pWidget)\n{\n    if (AcroShouldHideWidget(pWidget)) return STATE_FIXED;\n', 'hide hook')
wr(p, s)
print('OK  widget penumpang / tinju')

# ------------------------------------------------------------ 7. Tombol G -> ikon penumpang
p = S + '/gui/samp_widgets/buttonpanel.cpp'
s = rd(p)
ICON = '''extern bool OpenButton;

/* Tombol panel berbentuk ikon (tanpa teks). kind 0 = naik sebagai penumpang */
class IconCButton : public CButton
{
public:
	IconCButton(float font_size, int kind) : CButton("MM", font_size), m_kind(kind) {}

	virtual void draw(ImGuiRenderer* renderer) override
	{
		if (OpenButton == false) return;

		ImVec2 a = absolutePosition();
		ImVec2 sz = size();
		renderer->drawGlassButton(a, ImVec2(a.x + sz.x, a.y + sz.y), UISettings::buttonColor(), focused());

		ImColor ic = focused() ? ImColor(0.07f, 0.07f, 0.07f) : ImColor(1.0f, 1.0f, 1.0f);
		float s = (sz.x < sz.y ? sz.x : sz.y) * 0.5f;
		float cx = a.x + sz.x * 0.5f;
		float cy = a.y + sz.y * 0.5f;

		if (m_kind == 0)
		{
			// penumpang: kepala + bahu di dalam siluet kursi
			float hr = s * 0.20f;
			renderer->drawRoundedRect(ImVec2(cx - hr, cy - s * 0.62f), ImVec2(cx + hr, cy - s * 0.22f), ic, hr, true);   // kepala
			renderer->drawRoundedRect(ImVec2(cx - s * 0.38f, cy - s * 0.12f), ImVec2(cx + s * 0.38f, cy + s * 0.42f), ic, s * 0.16f, true); // badan
			renderer->drawLine(ImVec2(cx - s * 0.62f, cy + s * 0.62f), ImVec2(cx + s * 0.62f, cy + s * 0.62f), ic, 2.0f); // dudukan
			renderer->drawLine(ImVec2(cx - s * 0.62f, cy - s * 0.30f), ImVec2(cx - s * 0.62f, cy + s * 0.62f), ic, 2.0f); // sandaran
		}
	}

private:
	int m_kind;
};

bool bNeedEnterVehicle = false;'''
G_PAT = r'CButton\*\s*m_bG\s*=\s*new\s+CButton\(\s*"G"\s*,[^;]*\);'
if len(re.findall(G_PAT, s)) == 1 and len(re.findall(r'bool bNeedEnterVehicle = false;', s)) == 1:
    s = patch(s, r'bool bNeedEnterVehicle = false;', ICON, 'icon class')
    s = patch(s, G_PAT,
              'CButton* m_bG = new IconCButton(UISettings::fontSize() / 2, 0); // ikon penumpang (dulu teks G)', 'G icon')
else:
    # tidak fatal: ikon G hanya kosmetik, jangan sampai menggagalkan build
    print('PERINGATAN: tombol G tidak ditemukan persis satu kali, ikon G dilewati. Baris terkait:')
    for i, line in enumerate(s.splitlines(), 1):
        if 'm_bG' in line or 'bNeedEnterVehicle' in line:
            print('   %d: %s' % (i, line.strip()[:140]))
wr(p, s)
print('OK  tombol G (lihat pesan di atas bila dilewati)')

# ------------------------------------------------------------ 8. Diagnosa: id RPC yang pertama kali masuk
p = S + '/vendor/raknet/RakPeer.cpp'
s = rd(p)
RPCLOG = '''rpcIndex = rpcMap.GetIndexFromFunctionName(uniqueIdentifier);
	{
		// diagnosa: catat tiap id RPC saat pertama kali masuk (terdaftar atau tidak)
		static bool s_seenRpc[256];
		unsigned int idRpc = (unsigned int)((uintptr_t)uniqueIdentifier & 0xFF);
		if (!s_seenRpc[idRpc])
		{
			s_seenRpc[idRpc] = true;
			extern void FLog(const char* fmt, ...);
			FLog("RPC id=%u pertama kali masuk, terdaftar=%d", idRpc, rpcIndex != UNDEFINED_RPC_INDEX ? 1 : 0);
		}
	}'''
s = patch(s, r'rpcIndex = rpcMap\.GetIndexFromFunctionName\(uniqueIdentifier\);', RPCLOG, 'rpc log')
wr(p, s)
print('OK  log id RPC')
print('SEMUA PATCH TAHAP 7 BERHASIL')

# ------------------------------------------------------------ 9. Desync: sirine, NOS, senjata, kendaraan telat tampil
# 9a. CVehicle::SirenEnabled() kondisinya TERBALIK (if(!m_pVehicle) return m_pVehicle->...): selalu false
#     -> sirine Android tidak pernah terkirim ke pemain lain.
p = S + '/game/vehicle.cpp'
s = rd(p)
s = patch(s, r'bool CVehicle::SirenEnabled\(\)\s*\{\s*if\(!m_pVehicle\)\s*return m_pVehicle->m_nVehicleFlags\.bSirenOrAlarm;\s*return false;\s*\}',
          'bool CVehicle::SirenEnabled()\n{\n\tif(m_pVehicle)\n\t\treturn m_pVehicle->m_nVehicleFlags.bSirenOrAlarm;\n\n\treturn false;\n}', 'SirenEnabled')
wr(p, s)

# 9b. Hook pad NOS / lihat kiri / lihat kanan: tidak ada return di jalur pemain remote (nilai sampah) dan
#     lihat kiri/kanan salah memakai tombol FIRE (menimpa tombol tembak/NOS lokal) -> NOS salah muncul / desync.
p = S + '/game/pad.cpp'
s = rd(p)
def pad_hook(name, getter, key_remote, key_local):
    global s
    pat = (r'(%s\s*\(uintptr_t thiz\)\s*\{)\s*if\(CWorld::PlayerInFocus\)\s*\{.*?\n\s*\}\s*else\s*\{.*?\n\s*\}\s*\}'
           % re.escape(name))
    new = (r'\1' + '\n    if(CWorld::PlayerInFocus)\n        return RemotePlayerKeys[byteCurPlayer].bKeys[ePadKeys::%s] ? 1 : 0;\n'
           '    LocalPlayerKeys.bKeys[ePadKeys::%s] = %s(thiz);\n    return LocalPlayerKeys.bKeys[ePadKeys::%s];\n}') % (key_remote, key_local, getter, key_local)
    s = patch_keep(s, pat, lambda m, n=new: m.expand(n), 'pad ' + name)
pad_hook('int CPad__GetNitroFired_hook', 'CPad__GetNitroFired', 'KEY_FIRE', 'KEY_FIRE')
pad_hook('uint32_t CPad__GetLookLeft_hook', 'CPad__GetLookLeft', 'KEY_LOOK_LEFT', 'KEY_LOOK_LEFT')
pad_hook('uint32_t CPad__GetLookRight_hook', 'CPad__GetLookRight', 'KEY_LOOK_RIGHT', 'KEY_LOOK_RIGHT')
wr(p, s)

# 9c. Senjata remote "mengisi peluru terus": status RELOADING di-set ulang tiap paket aim sync sehingga reload tak pernah selesai
p = S + '/net/remoteplayer.cpp'
s = rd(p)
s = patch(s, r'if \(paimSync->byteWeaponState == WEAPONSTATE_RELOADING\)\s*pwstWeapon->dwState = \(eWeaponState\)2;\s*// Reloading',
          'if (paimSync->byteWeaponState == WEAPONSTATE_RELOADING)\n\t{\n\t\tif (pwstWeapon->dwState != 2) pwstWeapon->dwState = (eWeaponState)2;\t// Reloading (sekali saja, jangan diulang tiap paket)\n\t}', 'reload loop')
wr(p, s)

# 9d. Kendaraan baru kadang tidak terlihat/tembus sampai pemain pindah interior: pasang ulang ke dunia (Remove+Add)
#     tak lama setelah dibuat dan sekali lagi beberapa detik kemudian (hanya bila kosong).
p = S + '/net/vehiclepool.h'
s = rd(p)
s = patch(s, r'void ProcessPendingMods\(uint32_t dwTick\);', 'void ProcessPendingMods(uint32_t dwTick);\n\tuint32_t m_dwRefreshTick[MAX_VEHICLES];\n\tuint8_t  m_byteRefreshStage[MAX_VEHICLES];', 'pool.h refresh')
wr(p, s)
p = S + '/net/vehiclepool.cpp'
s = rd(p)
s = patch_keep(s, r'(    // fix: mod \(velg, NOS, dll\), paintjob dan warna body diantre, dipasang aman oleh ProcessPendingMods\n)',
               lambda m: m.group(1) + '    m_dwRefreshTick[new_veh->VehicleID] = GetTickCount() + 700;\n    m_byteRefreshStage[new_veh->VehicleID] = 0;\n', 'refresh init')
s = patch_keep(s, r'(    int budget = 1;\n)',
          lambda m: m.group(1) + '''    for (VEHICLEID rid = 0; rid < MAX_VEHICLES; rid++)
    {
        if (!m_dwRefreshTick[rid] || dwTick < m_dwRefreshTick[rid]) continue;
        CVehicle* rv = m_pVehicles[rid];
        if (!rv || !m_bVehicleSlotState[rid] || !rv->m_pVehicle || !GamePool_Vehicle_GetAt(rv->m_dwGTAId)) { m_dwRefreshTick[rid] = 0; continue; }
        if (pGame->GetActiveInterior() != m_pendingMod[rid].interior) { m_dwRefreshTick[rid] = dwTick + 1000; continue; }
        if (!rv->m_pVehicle->m_pRwObject) { m_dwRefreshTick[rid] = dwTick + 500; continue; }
        if (!rv->IsOccupied()) { rv->m_pVehicle->Remove(); rv->m_pVehicle->Add(); }
        if (++m_byteRefreshStage[rid] >= 2) m_dwRefreshTick[rid] = 0; else m_dwRefreshTick[rid] = dwTick + 2500;
    }
''', 'refresh loop')
wr(p, s)

# 9e. Diagnosa: catat tiap RPC yang tidak terdaftar atau id 57 (mod kendaraan) setiap kali masuk (maks 60x)
p = S + '/vendor/raknet/RakPeer.cpp'
s = rd(p)
s = patch_keep(s, r'(\t\tstatic bool s_seenRpc\[256\];\n)',
          lambda m: m.group(1) + '''		static int s_rpcCount;
		{
			unsigned int idChk = (unsigned int)((uintptr_t)uniqueIdentifier & 0xFF);
			if ((rpcIndex == UNDEFINED_RPC_INDEX || idChk == 57) && s_rpcCount < 60)
			{
				s_rpcCount++;
				extern void FLog(const char* fmt, ...);
				FLog("RPC masuk id=%u terdaftar=%d (kemungkinan mod kendaraan runtime)", idChk, rpcIndex != UNDEFINED_RPC_INDEX ? 1 : 0);
			}
		}
''', 'rpc diag 2')
wr(p, s)
print('OK  desync: sirine, NOS, reload, kendaraan telat tampil, diagnosa RPC')

# 9f. Inisialisasi array antrean mod/refresh di konstruktor pool (kalau tidak, isi sampah -> proses acak)
p = S + '/net/vehiclepool.cpp'
s = rd(p)
s = patch_keep(s, r'(CVehiclePool::CVehiclePool\(\)\s*\{\s*for \(int i = 0; i < MAX_VEHICLES; i\+\+\)\s*\{\s*m_pVehicles\[i\] = nullptr;)',
               lambda m: m.group(1) + '\n        memset(&m_pendingMod[i], 0, sizeof(m_pendingMod[i]));\n        m_dwRefreshTick[i] = 0;\n        m_byteRefreshStage[i] = 0;', 'pool ctor init')
wr(p, s)
print('OK  init array pool')


# ------------------------------------------------------------ 10. Spawn/pilih karakter tidak bisa disentuh (server roleplay)
# Akar masalah (dari log): SetSelectState(false) SELALU mengirim ClickTextDraw(0xFFFF) ke server = "pemain menekan ESC".
# Saat server memanggil CancelSelectTextDraw, client membalas "ESC", lalu skrip roleplay merespons (pilih ulang / batal lagi)
# -> perulangan enable=0/enable=1 ratusan kali; di sela-selanya mode pilih mati sehingga sentuhan Spawn hilang,
# dan tiap batal juga membuka kunci pemain yang dibekukan server. SA-MP asli hanya mengirim klik saat pemain menekan ESC.
p = S + '/net/textdrawpool.h'
s = rd(p)
s = patch(s, r'void SetSelectState\(bool bState, uint32_t dwColor = 0\);',
          'void SetSelectState(bool bState, uint32_t dwColor = 0, bool bNotifyServer = true);', 'select h')
wr(p, s)

p = S + '/net/textdrawpool.cpp'
s = rd(p)
s = patch(s, r'void CTextDrawPool::SetSelectState\(bool bState, uint32_t dwColor\)\s*\{',
          'extern bool g_bAcroServerFrozen;\n\nvoid CTextDrawPool::SetSelectState(bool bState, uint32_t dwColor, bool bNotifyServer)\n{', 'select cpp sig')
s = patch(s, r'pGame->DisplayHUD\(true\);\s*FLog\("SelectTextDraw: nonaktif"\);\s*pGame->FindPlayerPed\(\)->TogglePlayerControllable\(true\);\s*SendClick\(\);',
          'pGame->DisplayHUD(true);\n        FLog("SelectTextDraw: nonaktif (dari %s)", bNotifyServer ? "pemain" : "server");\n        if (!g_bAcroServerFrozen) pGame->FindPlayerPed()->TogglePlayerControllable(true);\n\n        // hanya kirim "ESC" bila pemain yang menutup (tombol ESC), bukan saat server yang membatalkan\n        if (bNotifyServer) SendClick();',
          'select cpp body')
wr(p, s)

p = S + '/net/scriptrpc.cpp'
s = rd(p)
s = patch(s, r'pNetGame->GetTextDrawPool\(\)->SetSelectState\(bEnable \? true : false, dwColor\);',
          'pNetGame->GetTextDrawPool()->SetSelectState(bEnable ? true : false, dwColor, false); // dari server: jangan balas ESC', 'select rpc')
wr(p, s)
print('OK  Spawn: batal dari server tidak lagi membalas ESC / membuka kunci')


# ------------------------------------------------------------ 11. Tombol panel tersembunyi masih menerima sentuhan + tombol penumpang baru
# 11a. Saat layar pilih karakter/spawn, tombol panel (TAB, ESC, ...) walau tidak terlihat masih menangkap sentuhan,
#      sehingga menimpa nama karakter / tombol Spawn yang berada di area yang sama. Sekarang UI diabaikan di layar itu.
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch_keep(s, r'(\tif \(\(int\)locked != s_last\)\s*\{.*?\n\t\}\n\treturn locked;\n\}\n)',
               lambda m: m.group(1) + '''
// true = layar pilih karakter / spawn / SelectTextDraw: UI panel tidak boleh menerima sentuhan
bool AcroSelectScreenActive()
{
	if (!pNetGame || pNetGame->GetGameState() != GAMESTATE_CONNECTED) return false;
	CTextDrawPool* pTD = pNetGame->GetTextDrawPool();
	CPlayerPool* pPP = pNetGame->GetPlayerPool();
	if (pTD && pTD->GetState()) return true;
	if (pTD && pPP && pPP->GetLocalPlayer() && !pPP->GetLocalPlayer()->IsSpawnedForInput() && pTD->HasAnyTextDraw()) return true;
	return false;
}
''', 'AcroSelectScreenActive')
wr(p, s)

p = S + '/gui/gui.cpp'
s = rd(p)
s = patch_keep(s, r'(\tWidget::touchEvent\(pos, type\);\n\}\n\nenum eTouchType)',
               lambda m: '\t{ extern bool AcroSelectScreenActive(); if (AcroSelectScreenActive()) return; }\n' + m.group(1), 'gui touch block')
s = patch_keep(s, r'(\tm_voiceButton = new VoiceButton\(\);)',
               lambda m: '\t{ extern Widget* CreatePassengerButton(); this->addChild(CreatePassengerButton()); }\n' + m.group(1), 'gui add passenger')
wr(p, s)

# 11b. Tombol penumpang: dihapus dari deretan >> dan dipindah jadi tombol sentuh di samping tombol "naik pengemudi"
p = S + '/gui/samp_widgets/buttonpanel.cpp'
s = rd(p)
s = patch_keep(s, r'(\tthis->addChild\(m_bG\);)', lambda m: '\t// tombol penumpang dipindah ke samping tombol naik kendaraan (PassengerButton)', 'panel remove G')
s = patch_keep(s, r'(bool bNeedEnterVehicle = false;)',
               lambda m: '''bool AcroSelectScreenActive();
extern bool bNeedEnterVehicle;
extern CGame* pGame;

/* Tombol sentuh "naik sebagai penumpang": muncul di sebelah kiri tombol naik pengemudi bila ada kendaraan dekat */
class PassengerButton : public Widget
{
public:
	PassengerButton()
	{
		ImVec2 d = ImGui::GetIO().DisplaySize;
		float r = d.y * 0.066f;
		setFixedSize(ImVec2(r * 2.0f, r * 2.0f));
		setPosition(ImVec2(d.x * 0.880f - r, d.y * 0.575f - r));
		m_cacheTick = 0; m_cacheShow = false;
	}

	bool shouldShow()
	{
		if (!pNetGame || pNetGame->GetGameState() != GAMESTATE_CONNECTED) return false;
		if (AcroSelectScreenActive()) return false;
		if (pUI && (pUI->keyboard()->visible() || pUI->dialog()->visible() || pUI->playertablist()->visible())) return false;
		CPlayerPool* pp = pNetGame->GetPlayerPool();
		if (!pp || !pp->GetLocalPlayer() || !pp->GetLocalPlayer()->IsSpawnedForInput()) return false;
		CPlayerPed* ped = pGame ? pGame->FindPlayerPed() : nullptr;
		if (!ped || !ped->m_pPed || ped->IsInVehicle()) return false;

		uint32_t now = GetTickCount();
		if (now - m_cacheTick > 200)
		{
			m_cacheTick = now;
			m_cacheShow = false;
			CVehiclePool* vp = pNetGame->GetVehiclePool();
			if (vp)
			{
				CVehicle* v = vp->GetAt(vp->FindNearestToLocalPlayerPed());
				if (v && v->m_pVehicle && v->m_pVehicle->GetDistanceFromLocalPlayerPed() < 8.0f) m_cacheShow = true;
			}
		}
		return m_cacheShow;
	}

	virtual void draw(ImGuiRenderer* renderer) override
	{
		if (!shouldShow()) return;
		ImVec2 a = absolutePosition();
		ImVec2 sz = size();
		renderer->drawGlassButton(a, ImVec2(a.x + sz.x, a.y + sz.y), UISettings::buttonColor(), focused());

		ImColor ic = focused() ? ImColor(0.07f, 0.07f, 0.07f) : ImColor(1.0f, 1.0f, 1.0f);
		float s = (sz.x < sz.y ? sz.x : sz.y) * 0.34f;
		float cx = a.x + sz.x * 0.5f;
		float cy = a.y + sz.y * 0.5f;
		// siluet kursi dengan orang duduk (penumpang)
		float hr = s * 0.20f;
		renderer->drawRoundedRect(ImVec2(cx - hr, cy - s * 0.66f), ImVec2(cx + hr, cy - s * 0.26f), ic, hr, true);
		renderer->drawRoundedRect(ImVec2(cx - s * 0.36f, cy - s * 0.16f), ImVec2(cx + s * 0.36f, cy + s * 0.40f), ic, s * 0.16f, true);
		renderer->drawLine(ImVec2(cx - s * 0.64f, cy + s * 0.64f), ImVec2(cx + s * 0.64f, cy + s * 0.64f), ic, 3.0f);
		renderer->drawLine(ImVec2(cx - s * 0.64f, cy - s * 0.34f), ImVec2(cx - s * 0.64f, cy + s * 0.64f), ic, 3.0f);
	}

	virtual void touchEvent(const ImVec2& pos, TouchType type) override
	{
		if (!shouldShow()) return;
		Widget::touchEvent(pos, type);
	}

	virtual void touchPopEvent() override { bNeedEnterVehicle = true; }

private:
	uint32_t m_cacheTick;
	bool m_cacheShow;
};

Widget* CreatePassengerButton() { return new PassengerButton(); }

bool bNeedEnterVehicle = false;''', 'panel passenger class')
wr(p, s)

# 11c. Diagnosa kendaraan "ghaib": catat bila objek kendaraan hilang dari pool game padahal masih aktif di server
p = S + '/net/vehiclepool.cpp'
s = rd(p)
s = patch_keep(s, r'(    int budget = 1;\n)',
               lambda m: m.group(1) + '''    {
        static bool s_gone[MAX_VEHICLES];
        for (VEHICLEID gid = 0; gid < MAX_VEHICLES; gid++)
        {
            CVehicle* gv = m_pVehicles[gid];
            bool active = gv && m_bVehicleSlotState[gid] && gv->m_pVehicle;
            bool gone = active && !GamePool_Vehicle_GetAt(gv->m_dwGTAId);
            if (gone && !s_gone[gid]) FLog("Kendaraan %d hilang dari pool game padahal masih aktif (desync 'ghaib')", (int)gid);
            s_gone[gid] = gone;
        }
    }
''', 'ghost diag')
wr(p, s)
print('OK  tombol panel tak menerima sentuhan di layar spawn, tombol penumpang baru, diagnosa kendaraan ghaib')


# ======================================================================== BAGIAN 12 (perbaikan 21 Nov)
# 12a. Tombol panel (<< TAB ESC ALT H Y N F 2) tidak boleh menerima sentuhan saat panel ditutup,
#      dan tombol ">>" tidak menerima sentuhan saat panel terbuka (dulu hanya "tidak digambar", sentuhan tetap masuk)
p = S + '/gui/widgets/button.h'
s = rd(p)
s = patch_keep(s, r'(class (?:CButton|OButton) : public Widget\n\{.*?\tvirtual void touchPopEvent\(\) override;\n)',
               lambda m: m.group(1) + '\tvirtual void touchEvent(const ImVec2& pos, TouchType type) override;\n',
               'button.h touchEvent', count=2)
wr(p, s)
p = S + '/gui/widgets/button.cpp'
s = rd(p)
s += """

// fix: panel tertutup -> tombol di dalamnya tidak boleh bisa dipencet (walau tidak tergambar)
void CButton::touchEvent(const ImVec2& pos, TouchType type)
{
	if (OpenButton == false) return;
	Widget::touchEvent(pos, type);
}

// fix: panel terbuka -> tombol ">>" sudah pindah keluar layar, jangan terima sentuhan
void OButton::touchEvent(const ImVec2& pos, TouchType type)
{
	if (OpenButton == true) return;
	Widget::touchEvent(pos, type);
}
"""
wr(p, s)

# 12b. Kunci kontrol "belum spawn" hanya saat layar pilih-karakter (dialog Spawn << >>) benar-benar tampil.
#      Dulu: tidak spawn + ada textdraw apa pun -> terkunci selamanya (login selesai tapi tidak bisa menyentuh apa pun).
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'else if \(pTD && pPP && pPP->GetLocalPlayer\(\) &&\s*!pPP->GetLocalPlayer\(\)->IsSpawnedForInput\(\) && pTD->HasAnyTextDraw\(\)\) \{ locked = true; why = "belum spawn"; \}',
          'else if (pPP && pPP->GetLocalPlayer() && !pPP->GetLocalPlayer()->IsSpawnedForInput() &&\n'
          '\t\t\t\t pUI && pUI->spawn() && pUI->spawn()->visible()) { locked = true; why = "layar pilih karakter"; }',
          'lock belum spawn')
s = patch(s, r'if \(pTD && pPP && pPP->GetLocalPlayer\(\) && !pPP->GetLocalPlayer\(\)->IsSpawnedForInput\(\) && pTD->HasAnyTextDraw\(\)\) return true;',
          'if (pPP && pPP->GetLocalPlayer() && !pPP->GetLocalPlayer()->IsSpawnedForInput() &&\n'
          '\t\tpUI && pUI->spawn() && pUI->spawn()->visible()) return true;',
          'select screen active')
wr(p, s)

# 12c. Widget bawaan GTA (naik mobil, lari, gas, rem): sinkronkan status enable.
#      Dulu kita memaksa SetEnabled(false) lalu berhenti, sehingga saat kondisi normal kembali widget tetap
#      "mati" (tidak tergambar) tapi Update jalan lagi -> tombol tak terlihat namun bisa dipencet, atau sebaliknya.
p = S + '/game/Widgets/WidgetGta.cpp'
s = rd(p)
s = patch(s, r'struct AcroWidgetEntry \{ CWidgetGta\* w; char name\[24\]; \};',
          'struct AcroWidgetEntry { CWidgetGta* w; char name[24]; bool intended; bool forced; };', 'entry struct')
s = patch(s, r'(    g_acroWidgets\[g_acroWidgetCount\]\.w = w;\n)',
          '    g_acroWidgets[g_acroWidgetCount].w = w;\n    g_acroWidgets[g_acroWidgetCount].intended = false;\n    g_acroWidgets[g_acroWidgetCount].forced = false;\n',
          'entry init')
s = patch(s, r'(static bool AcroShouldHideWidget\(CWidgetGta\* w\))',
          'static AcroWidgetEntry* AcroFindWidget(CWidgetGta* w)\n{\n    for (int i = 0; i < g_acroWidgetCount; i++)\n        if (g_acroWidgets[i].w == w) return &g_acroWidgets[i];\n    return nullptr;\n}\n\n'
          'static bool AcroShouldHideWidget(CWidgetGta* w)', 'find helper')
s = patch(s, r'void CWidget__SetEnabled_hook\(CWidgetGta\* pWidget, bool bEnabled\)\n\{\n    if\(pNetGame\)\n    \{\n        switch\(ProcessFixedWidget\(pWidget\)\)\n        \{\n            case STATE_NONE: break;\n            case STATE_FIXED:\n                bEnabled = false;\n                break;\n        \}\n    \}\n',
          'void CWidget__SetEnabled_hook(CWidgetGta* pWidget, bool bEnabled)\n{\n    AcroWidgetEntry* e = AcroFindWidget(pWidget);\n    if (e) { e->intended = bEnabled; e->forced = false; }\n    if(pNetGame)\n    {\n        switch(ProcessFixedWidget(pWidget))\n        {\n            case STATE_NONE: break;\n            case STATE_FIXED:\n                bEnabled = false;\n                if (e) e->forced = true;\n                break;\n        }\n    }\n',
          'SetEnabled hook')
s = patch(s, r'void CWidgetButton__Update_hook\(CWidgetButton\* thiz\) \{\n    if\(pNetGame\)\n    \{\n        switch\(ProcessFixedWidget\(thiz\)\)\n        \{\n            case STATE_NONE: break;\n            case STATE_FIXED: return;\n        \}\n    \}\n',
          'void CWidgetButton__Update_hook(CWidgetButton* thiz) {\n    if(pNetGame)\n    {\n        AcroWidgetEntry* e = AcroFindWidget(thiz);\n        switch(ProcessFixedWidget(thiz))\n        {\n            case STATE_NONE:\n                if (e && e->forced) { e->forced = false; CWidget__SetEnabled(thiz, e->intended); }\n                break;\n            case STATE_FIXED:\n                if (e) { e->forced = true; CWidget__SetEnabled(thiz, false); }\n                return;\n        }\n    }\n',
          'Update hook')
wr(p, s)
print('OK  panel tak bisa disentuh saat tertutup, kunci spawn hanya di layar pilih karakter, sinkron widget GTA')

# 12d. BUG dari tahap 11: layar pilih karakter memblokir SEMUA sentuhan ke UI, termasuk tombol << Spawn >> milik dialog Spawn
#      sendiri. Sekarang saat layar itu aktif, hanya dialog Spawn yang boleh menerima sentuhan (panel dll tetap diblokir).
p = S + '/gui/gui.cpp'
s = rd(p)
s = patch(s, r'\{ extern bool AcroSelectScreenActive\(\); if \(AcroSelectScreenActive\(\)\) return; \}',
          '{ extern bool AcroSelectScreenActive(); if (AcroSelectScreenActive()) { if (m_spawn && m_spawn->visible()) m_spawn->touchEvent(pos, type); return; } }',
          'spawn dialog tetap menerima sentuhan')
wr(p, s)
print('OK  tombol Spawn << >> bisa disentuh lagi')

# ======================================================================== BAGIAN 13 (22 Nov)
# 13a. Tekstur "setengah"/kosong + "rled error 3": ukuran sumber RLE diambil dari OS_FileRead TERAKHIR (variabel global,
#      ditimpa thread lain / sudah di-nol-kan), sehingga dekompresi berhenti di tengah (ikon separo) atau tidak jalan sama
#      sekali (ikon hilang). Sekarang: variabel per-thread, dan batas sumber hanya saran (dilewati -> lanjut seperti kode asli GTA).
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'static uint32_t dwRLEDecompressSourceSize = 0;',
          'static thread_local uint32_t dwRLEDecompressSourceSize = 0;', 'rle thread_local')
s = patch(s, r'void RLEDecompress_hook\(uint8_t\* pDest.*?\n\}\n', """void RLEDecompress_hook(uint8_t* pDest, size_t uiDestSize, const uint8_t* pSrc, size_t uiSegSize, uint32_t uiEscape) {

    if (!pDest || !pSrc || uiDestSize == 0 || uiSegSize == 0) return;

    size_t srcLimit = dwRLEDecompressSourceSize; // 0 = tidak diketahui
    const uint8_t* pTempSrc = pSrc;
    const uint8_t* const pEndOfDest = pDest + uiDestSize;
    static int s_loose = 0;

    while (pDest < pEndOfDest) {
        if (srcLimit && (size_t)(pTempSrc - pSrc) >= srcLimit) {
            // ukuran sumber yang tercatat lebih kecil dari datanya (catatan basi): lanjut seperti kode asli
            if (s_loose++ < 5) FLog("RLE: batas sumber %u terlewati, dilanjutkan tanpa batas", (unsigned)srcLimit);
            srcLimit = 0;
        }
        if (*pTempSrc == uiEscape) {
            uint8_t ucCurSeg = pTempSrc[1];
            while (ucCurSeg--) {
                if (pDest + uiSegSize > pEndOfDest) { dwRLEDecompressSourceSize = 0; return; } // jangan menulis di luar buffer tujuan
                memcpy(pDest, pTempSrc + 2, uiSegSize);
                pDest += uiSegSize;
            }
            pTempSrc += 2 + uiSegSize;
        } else {
            size_t n = (size_t)(pEndOfDest - pDest);
            if (n > uiSegSize) n = uiSegSize;
            memcpy(pDest, pTempSrc, n);
            pDest += uiSegSize;
            pTempSrc += uiSegSize;
        }
    }

    dwRLEDecompressSourceSize = 0;
}
""", 'rle hook')

# 13c. Pemain dibekukan server (misal checkpoint side job bus) TIDAK boleh mengunci semua tombol:
#      skrip server sering menunggu tombol (Y/N/ALT/F). Kunci layar hanya untuk SelectTextDraw / layar pilih karakter.
s = patch(s, r'if \(g_bAcroServerFrozen\) \{ locked = true; why = "server membekukan pemain"; \}\s*else if \(pTD && pTD->GetState\(\)\)',
          'if (pTD && pTD->GetState())', 'frozen tidak mengunci')

# 13e. Profil frame: tiap 5 detik catat rata-rata ms per frame, ms HUD+textdraw, ms UI (bahan untuk optimasi FPS)
s = patch(s, r'void Render2dStuff\(\)\n\{\n',
          '#include <chrono>\nvoid Render2dStuff()\n{\n    auto acroT0 = std::chrono::steady_clock::now();\n', 'profil awal')
s = patch(s, r'if \(pUI\) pUI->render\(\);\n\}\n\n/\* =+ \*/\n\nint \(\*CRadar__SetCoordBlip\)', """auto acroT1 = std::chrono::steady_clock::now();
    if (pUI) pUI->render();
    {
        auto acroT2 = std::chrono::steady_clock::now();
        static double sHud = 0, sUi = 0; static int sN = 0;
        static auto sWin = acroT2;
        sHud += std::chrono::duration<double, std::milli>(acroT1 - acroT0).count();
        sUi  += std::chrono::duration<double, std::milli>(acroT2 - acroT1).count();
        sN++;
        double win = std::chrono::duration<double, std::milli>(acroT2 - sWin).count();
        if (win >= 5000.0)
        {
            FLog("PROFIL 5dtk: %d frame, %.1f ms/frame (%.0f FPS), HUD+textdraw %.2f ms, UI %.2f ms",
                 sN, win / sN, sN * 1000.0 / win, sHud / sN, sUi / sN);
            sHud = sUi = 0; sN = 0; sWin = acroT2;
        }
    }
}

/* =============================================================================== */

int (*CRadar__SetCoordBlip)""", 'profil akhir')
wr(p, s)

# 13b. Cahaya lampu jalan yang menempel di aspal (static shadow) ikut dimatikan oleh RET lama -> aktifkan lagi.
p = S + '/game/patches.cpp'
s = rd(p)
s = patch(s, r'\tCHook::RET\("_ZN8CShadows19RenderStaticShadowsEb"\);[^\n]*\n',
          '\t// CShadows::RenderStaticShadows = cahaya lampu jalan di aspal; default MATI (FPS); nyalakan lewat settings.ini [gui] StaticShadows=1\n\tif (pSettings && !pSettings->Get().bStaticShadows) CHook::RET("_ZN8CShadows19RenderStaticShadowsEb");\n',
          'static shadows toggle')
wr(p, s)

p = S + '/settings.h'
s = rd(p)
s = patch_keep(s, r'(\tbool bPassengerUseTexture;)', lambda m: '\tbool bStaticShadows;\n' + m.group(1), 'settings.h StaticShadows')
wr(p, s)
p = S + '/settings.cpp'
s = rd(p)
s = patch_keep(s, r'(\tm_Settings\.bPassengerUseTexture = )', lambda m: '\tm_Settings.bStaticShadows = reader.GetBoolean("gui", "StaticShadows", true);\n' + m.group(1), 'settings.cpp StaticShadows')
wr(p, s)

# 15. Tombol voice digeser ~1% ke kiri (500 -> 493.6 dari lebar basis 640)
p = S + '/gui/uisettings.cpp'
s = rd(p)
s = patch(s, r'ImVec2\(500\.0f, 180\.0f', 'ImVec2(493.6f, 180.0f', 'voice 1% kiri')
wr(p, s)

# 15b. Log damage untuk diagnosa tonjok/tembak PC <-> Android
p = S + '/net/localplayer.cpp'
s = rd(p)
s = patch_keep(s, r'(void CLocalPlayer::SendTakeDamageEvent\([^)]*\)\s*\{\n)', lambda m: m.group(1) + '\tFLog("DAMAGE kirim TAKE dari=%d faktor=%.2f senjata=%d bagian=%d", PlayerID, fDamageFactor, weaponType, pedPieceType);\n', 'log take')
s = patch_keep(s, r'(void CLocalPlayer::SendGiveDamageEvent\([^)]*\)\s*\{\n)', lambda m: m.group(1) + '\tFLog("DAMAGE kirim GIVE ke=%d faktor=%.2f senjata=%d bagian=%d", PlayerID, fDamageFactor, weaponType, pedPieceType);\n', 'log give')
wr(p, s)

# 13d. Tombol penumpang memakai tekstur "PassengerButton" dari mobile.txt bila ada (cadangan: gambar vektor)
p = S + '/gui/samp_widgets/buttonpanel.cpp'
s = rd(p)
s = patch(s, r'm_cacheTick = 0; m_cacheShow = false;',
          'm_cacheTick = 0; m_cacheShow = false; m_tex = nullptr; m_texTried = false;', 'pb ctor')
s = patch(s, r'if \(!shouldShow\(\)\) return;\s*ImVec2 a = absolutePosition\(\);', """if (!shouldShow()) return;
		if (!m_texTried) { m_texTried = true; m_tex = (RwTexture*)CUtil::LoadTextureFromDB("mobile", "PassengerButton"); }
		if (m_tex && m_tex->raster)
		{
			ImVec2 ta = absolutePosition();
			renderer->drawImage(ta, ta + size(), (ImTextureID)m_tex->raster);
			return;
		}
		ImVec2 a = absolutePosition();""", 'pb draw')
s = patch(s, r'uint32_t m_cacheTick;\s*bool m_cacheShow;\s*\};',
          'uint32_t m_cacheTick;\n\tbool m_cacheShow;\n\tRwTexture* m_tex;\n\tbool m_texTried;\n};', 'pb members')
wr(p, s)
print('OK  tekstur RLE tidak terpotong, lampu jalan aktif, beku server tidak kunci tombol, tombol penumpang pakai tekstur, profil FPS')

# ======================================================================== BAGIAN 14 (22 Nov, dari log baru)
# 14a. Tombol bawaan GTA nyangkut (lari saat di mobil, panah setir saat jalan kaki). Penyebab: widget "lari" tidak punya nama
#      (nama kosong) sehingga aturan lama tidak pernah kena, dan widget yang Update-nya dilewati membeku di keadaan terakhir.
#      Sekarang dikenali dari POSISI (lari menimpa tombol gas; panah setir ada di kiri-bawah), dan saat disembunyikan
#      status + alpha dipaksa mati lalu dipulihkan persis saat boleh tampil lagi.
p = S + '/game/Widgets/WidgetGta.cpp'
s = rd(p)
s = patch(s, r'bool intended; bool forced; \};', 'bool intended; bool forced; uint8_t savedAlpha; bool alphaSaved; };', 'entry alpha')
s = patch(s, r'(    g_acroWidgets\[g_acroWidgetCount\]\.forced = false;\n)',
          '    g_acroWidgets[g_acroWidgetCount].forced = false;\n    g_acroWidgets[g_acroWidgetCount].savedAlpha = 255;\n    g_acroWidgets[g_acroWidgetCount].alphaSaved = false;\n', 'entry alpha init')
s = patch(s, r'    CPlayerPed\* pPed = pGame->FindPlayerPed\(\);\n    if \(!pPed \|\| !pPed->m_pPed\) return false;\n    if \(!pPed->IsInVehicle\(\)\) return false;\n',
"""    CPlayerPed* pPed = pGame->FindPlayerPed();
    if (!pPed || !pPed->m_pPed) return false;
    bool inVeh = pPed->IsInVehicle();

    CWidgetGta* acc = m_pWidgets[WidgetIDs::WIDGET_ACCELERATE];
    CWidgetGta* brk = m_pWidgets[WidgetIDs::WIDGET_BRAKE];
    if (acc && brk && w != acc && w != brk && w->m_RectScreen.right > w->m_RectScreen.left)
    {
        float aw = acc->m_RectScreen.right - acc->m_RectScreen.left;
        if (aw < 0) aw = -aw;
        float ax = (acc->m_RectScreen.left + acc->m_RectScreen.right) * 0.5f;
        float ay = (acc->m_RectScreen.top + acc->m_RectScreen.bottom) * 0.5f;
        float bx = (brk->m_RectScreen.left + brk->m_RectScreen.right) * 0.5f;
        float cx = (w->m_RectScreen.left + w->m_RectScreen.right) * 0.5f;
        float cy = (w->m_RectScreen.top + w->m_RectScreen.bottom) * 0.5f;
        if (aw > 1.0f)
        {
            // tombol lari/loncat yang menimpa tombol gas -> sembunyikan saat di kendaraan
            if (inVeh && fabsf(cx - ax) < aw * 0.35f && fabsf(cy - ay) < aw * 0.35f) return true;
            // panah setir kiri/kanan (kiri-bawah) -> sembunyikan saat jalan kaki
            if (!inVeh && (!strcmp(n, "hud_left") || !strcmp(n, "hud_right")) &&
                cx < bx - aw * 0.5f && fabsf(cy - ay) < aw * 0.8f) return true;
        }
    }
    if (!inVeh) return false;
""", 'hide rules posisi')
s = patch(s, r'            case STATE_NONE:\n                if \(e && e->forced\) \{ e->forced = false; CWidget__SetEnabled\(thiz, e->intended\); \}\n                break;\n            case STATE_FIXED:\n                if \(e\) \{ e->forced = true; CWidget__SetEnabled\(thiz, false\); \}\n                return;\n',
"""            case STATE_NONE:
                if (e && e->forced)
                {
                    e->forced = false;
                    if (e->alphaSaved) { thiz->m_Color.a = e->savedAlpha; e->alphaSaved = false; }
                    CWidget__SetEnabled(thiz, e->intended);
                }
                break;
            case STATE_FIXED:
                if (e)
                {
                    if (!e->alphaSaved && thiz->m_Color.a != 0) { e->savedAlpha = thiz->m_Color.a; e->alphaSaved = true; }
                    e->forced = true;
                    thiz->m_bEnabled = false;
                    thiz->m_bCachedEnabled = false;
                    thiz->m_Color.a = 0;
                }
                return;
""", 'update hook paksa mati')
wr(p, s)

# 14b. Profil lebih rinci: waktu NetGame::Process (jaringan + pemain + kendaraan) per frame
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'#include <chrono>\nvoid Render2dStuff\(\)',
          '#include <chrono>\ndouble g_acroProfNet = 0, g_acroProfPl = 0, g_acroProfVeh = 0;\nvoid Render2dStuff()', 'profil global')
s = patch(s, r'FLog\("PROFIL 5dtk:.*?sWin = acroT2;',
"""FLog("PROFIL 5dtk: %d frame, %.1f ms/frame (%.0f FPS), HUD+textdraw %.2f, UI %.2f, NET %.2f [pemain %.2f, kendaraan %.2f] ms",
                 sN, win / sN, sN * 1000.0 / win, sHud / sN, sUi / sN, g_acroProfNet / sN, g_acroProfPl / sN, g_acroProfVeh / sN);
            FLog("STREAM: terpakai %zu MB / tersedia %zu MB, kendaraan dimuat maks %u", (size_t)(CStreaming::ms_memoryUsed >> 20), (size_t)(CStreaming::ms_memoryAvailable >> 20), (unsigned)CStreaming::desiredNumVehiclesLoaded);
            sHud = sUi = 0; sN = 0; sWin = acroT2; g_acroProfNet = g_acroProfPl = g_acroProfVeh = 0;""", 'profil print')
wr(p, s)

p = S + '/main.cpp'
s = rd(p)
s = patch(s, r'if \(pNetGame\) \{\s*pNetGame->Process\(\);\s*\}',
"""if (pNetGame) {
		extern double g_acroProfNet;
		auto acroN0 = std::chrono::steady_clock::now();
		pNetGame->Process();
		g_acroProfNet += std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - acroN0).count();
	}""", 'profil net main')
s = (s[:3] + '#include <chrono>\n' + s[3:]) if s.startswith('\xef\xbb\xbf') else ('#include <chrono>\n' + s)
wr(p, s)

p = S + '/net/netgame.cpp'
s = rd(p)
s = patch(s, r'\tif \(GetPlayerPool\(\)\) \{\s*GetPlayerPool\(\)->Process\(\);\s*\}\s*if\(GetVehiclePool\(\)\) \{\s*GetVehiclePool\(\)->Process\(\);\s*\}',
"""	extern double g_acroProfPl, g_acroProfVeh;
	if (GetPlayerPool()) {
		auto acroP0 = std::chrono::steady_clock::now();
		GetPlayerPool()->Process();
		g_acroProfPl += std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - acroP0).count();
	}

	if(GetVehiclePool()) {
		auto acroV0 = std::chrono::steady_clock::now();
		GetVehiclePool()->Process();
		g_acroProfVeh += std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - acroV0).count();
	}""", 'profil pools')
s = (s[:3] + '#include <chrono>\n' + s[3:]) if s.startswith('\xef\xbb\xbf') else ('#include <chrono>\n' + s)
wr(p, s)

# 14c. Diagnosa freeze: catat tiap perintah bekukan/lepas dari server beserta status di kendaraan
p = S + '/net/scriptrpc.cpp'
s = rd(p)
s = patch(s, r'(\tg_bAcroServerFrozen = \(byteControllable == 0\);\n)',
          '\tg_bAcroServerFrozen = (byteControllable == 0);\n\tFLog("Server %s pemain (di kendaraan=%d)", byteControllable ? "MELEPAS beku" : "MEMBEKUKAN", (pGame && pGame->FindPlayerPed() && pGame->FindPlayerPed()->IsInVehicle()) ? 1 : 0);\n',
          'freeze diag')
wr(p, s)
print('OK  tombol bawaan nyangkut (posisi + alpha), profil NET/pemain/kendaraan, diagnosa freeze')

# 16. Crash 32-bit (Redmi 6A): CSprite2d::Draw(UV) dipanggil lewat offset hard-code 0x1974EC yang bukan kode
#     (SIGSEGV pc=libGTASA+0x1974EC, pemanggil DrawTextureUV <- CTextDraw sprite). Ganti dengan gambar sendiri.
p = S + '/game/util.cpp'
s = rd(p)
s = patch(s, r'void DrawTextureUV\(uintptr_t texture, CRect\* rect, uint32_t dwColor, float \*uv\)\s*\{.*?\n\}\n',
"""void DrawTextureUV(uintptr_t texture, CRect* rect, uint32_t dwColor, float *uv)
{
	if (!texture || !rect || !uv) return;

	RwRenderStateSet(rwRENDERSTATETEXTUREFILTER, (void*)rwFILTERLINEAR);
#if VER_x32
	// 32-bit: jangan pakai alamat hard-code, gambar sendiri lewat CSprite2d buatan modul ini
	alignas(CSprite2d) static char s_acroSpriteBuf[sizeof(CSprite2d)];
	CSprite2d* spr = reinterpret_cast<CSprite2d*>(s_acroSpriteBuf);
	spr->m_pTexture = (RwTexture*)texture;
	CRGBA col;
	col.r = (uint8_t)(dwColor & 0xFF); col.g = (uint8_t)((dwColor >> 8) & 0xFF);
	col.b = (uint8_t)((dwColor >> 16) & 0xFF); col.a = (uint8_t)((dwColor >> 24) & 0xFF);
	spr->SetVertices(*rect, col, col, col, col, uv[0], uv[1], uv[2], uv[3], uv[4], uv[5], uv[6], uv[7]);
	spr->SetRenderState();
	RwIm2DRenderPrimitive(rwPRIMTYPETRIFAN, CSprite2d::maVertices, 4);
	RwRenderStateSet(rwRENDERSTATETEXTURERASTER, RWRSTATE(NULL));
	spr->m_pTexture = nullptr; // jangan sampai destruktor / pemilik lain terpengaruh
#else
	((void(*)(uintptr_t, CRect*, uint32_t*, float, float, float, float, float, float, float, float))
		(g_libGTASA + 0x6EDC5C))(texture, rect, &dwColor, uv[0], uv[1], uv[2], uv[3], uv[4], uv[5], uv[6], uv[7]);
#endif
}
""", 'DrawTextureUV 32-bit')
if '#include "sprite2d.h"' not in s:
    s = (s[:3] + '#include "sprite2d.h"\n' + s[3:]) if s.startswith('\xef\xbb\xbf') else ('#include "sprite2d.h"\n' + s)
wr(p, s)
print('OK  DrawTextureUV 32-bit tidak lagi lewat alamat hard-code (crash textdraw sprite Redmi 6A)')

# ===== BAGIAN 17: stiker / MaterialText (SetObjectMaterialText) tidak muncul =====
# Bug asli: `auto info = Encoding::cp2utf(text).c_str();` -> std::string sementara sudah hancur
# sebelum dipakai, jadi teks yang digambar sampah/kosong. Simpan string-nya dulu.
p = S + '/game/materialtextgenerator.cpp'
s = rd(p)
s = patch(s, r'auto info = Encoding::cp2utf\(text\)\.c_str\(\);',
"std::string infoStr = Encoding::cp2utf(text ? text : \"\");\n\t\tconst char* info = infoStr.c_str();",
'MaterialText dangling pointer')
wr(p, s)
print('OK  MaterialText: string teks stiker tidak lagi dangling pointer')

# ===== BAGIAN 18: FPS limiter ON=20fps, crash 32-bit saat pukul/tembak, spam lookup tekstur =====
# 18a. Frame limiter bawaan GTA: DoGameState menulis RsGlobal.maxFPS = (flag limiter ? 20 : 30).
#      Patch lama cuma mengubah cabang "30"; cabang "20" (limiter ON) tidak tersentuh -> FPS mentok 20.
p = S + '/game/patches.cpp'
s = rd(p)
s = patch(s, r'#if VER_x32\s*CHook::WriteMemory\(g_libGTASA \+ 0x005E49E0, \(uintptr_t\)& fps, 1\);\s*CHook::WriteMemory\(g_libGTASA \+ 0x005E492E, \(uintptr_t\)& fps, 1\);\s*#else',
"""#if VER_x32
    CHook::WriteMemory(g_libGTASA + 0x005E49E0, (uintptr_t)& fps, 1);
    CHook::WriteMemory(g_libGTASA + 0x005E49E6, (uintptr_t)& fps, 1); // cabang "frame limiter ON" (asli 20)
    CHook::WriteMemory(g_libGTASA + 0x005E492E, (uintptr_t)& fps, 1);
#else
    CHook::WriteMemory(g_libGTASA + 0x70A464, "\\xE8\\x0F\\x1E\\x32", 4); // mov w8,#20 -> orr w8,wzr,#60 (cabang limiter ON)""", 'FPS limiter ON cabang 20')
s = patch(s, r'(#if VER_x32\s*CHook::WriteMemory\(g_libGTASA \+ 0x005E49E0.*?\n#else\n    CHook::WriteMemory\(g_libGTASA \+ 0x70A464[^\n]*\n)\s*CHook::WriteMemory\(g_libGTASA \+ 0x70A38C', 
"""\\1    CHook::WriteMemory(g_libGTASA + 0x70A38C""", 'dummy-check') if False else s
wr(p, s)

# 18b. Crash Redmi 6A (SIGSEGV di CTaskSimpleUseGun::SetMoveAnim saat pukul/tembak):
#      di 32-bit offset libGTASA+0x4DD9E8 adalah INSTRUKSI (ldr r0,[r6,#0x18]), bukan konstanta float,
#      tapi hooks.cpp menimpanya dengan 0.015f -> instruksi rusak.
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'#if VER_x32\s*CHook::UnFuck\(g_libGTASA \+ 0x4DD9E8\);\s*\*\(float\*\)\(g_libGTASA \+ 0x4DD9E8\) = 0\.015f;\s*#else',
"#if VER_x32\n    // (dihapus) menimpa instruksi SetMoveAnim di libGTASA+0x4DD9E8 -> crash saat pukul/tembak di 32-bit\n#else", 'hapus tulis 0x4DD9E8')
wr(p, s)

# 18c. Lookup tekstur yang gagal diulang ribuan kali (ld_drv:blkdot dst.) dan tiap kegagalan menulis 6 baris log
#      (file + logcat + crashlytics). Ingat nama yang tidak ketemu, dan hilangkan log ributnya.
p = S + '/game/util.cpp'
s = rd(p)
s = patch(s, r'uintptr_t LoadTexture\(const char\* texname\)\s*\{\s*static char\* texdb\[\] = \{ "samp", "gta3", "gta_int", "player", "txd"\};.*?\n\}\n',
"""#include <unordered_set>
#include <string>
uintptr_t LoadTexture(const char* texname)
{
    static char* texdb[] = { "samp", "gta3", "gta_int", "player", "txd"};
    static std::unordered_set<std::string> s_missing;

    if (!texname) return 0;
    if (s_missing.find(texname) != s_missing.end()) return 0;

    for (int i = 0; i < sizeof(texdb) / sizeof(const char*); i++)
    {
        uintptr_t texture = (uintptr_t)CUtil::LoadTextureFromDB(texdb[i], texname);
        if (texture != 0) {
            return texture;
        }
    }

    s_missing.insert(texname);
    FLog("Texture: %s not found!", texname); // sekali saja per nama
    return 0;
}
""", 'LoadTexture negative cache')
wr(p, s)

p = S + '/util/CUtil.cpp'
s = rd(p)
s = patch(s, r'FLog\("Error: Texture \(%s\) not found in database \(%s\)", dbname, texture\);', '// (log dihapus: terlalu berisik)', 'CUtil err log')
s = patch(s, r'FLog\("WARNING! No tex = %s", name\);', '// (log dihapus: terlalu berisik)', 'CUtil warn log')
wr(p, s)
print('OK  limiter ON tidak lagi 20 FPS, crash pukul/tembak 32-bit, lookup tekstur gagal tidak diulang')

# ===== BAGIAN 19: PC -> Android tidak mengurangi darah (kebal) =====
# Di ComputeDamageResponse, baris pertama "damager bukan pemain lokal -> return true (lewati)" jalan SEBELUM
# cabang korban = pemain lokal. Akibatnya SendTakeDamageEvent tidak pernah terkirim saat pemain lain memukul/menembak
# pemain Android -> server tidak tahu, korban kebal. Android->PC aman karena damager = pemain lokal.
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'if \(pDamager != pGamePed && IsValidGamePed\(pGamePed\)\) /\* CCivilianPed \*/\s*return true;',
"""if (pDamager != pGamePed && IsValidGamePed(pGamePed)) /* CCivilianPed */
	{
		// jangan lewati bila pemain lain (remote) mengenai pemain lokal: harus dilaporkan sebagai TakeDamage
		bool remoteHitsLocal = (pPed == pGamePed) && pDamager &&
			(FindPlayerIDFromGtaPtr(pDamager) != INVALID_PLAYER_ID);
		if (!remoteHitsLocal) return true;
	}""", 'damage: remote -> local')
wr(p, s)
print('OK  damage PC->Android: TakeDamage sekarang terkirim saat pemain lain mengenai pemain lokal')

# ===== BAGIAN 20: crash SIGBUS 32-bit (ReadVector ke field struct packed), loop reload, penanda versi =====
VERSI = 'v4.38'

# 20a. SIGBUS Redmi 6A: ReadVector(float&,float&,float&) dipanggil dengan referensi ke field struct #pragma pack(1)
#      (vecMoveSpeed). Alamat field bisa tidak sejajar 4-byte, dan instruksi vstr di ARM32 mati (SIGBUS) bila begitu.
#      Baca ke float lokal dulu, baru salin dengan memcpy.
p = S + '/net/netgame.cpp'
s = rd(p)
s = patch(s, r'bsData\.ReadVector\(ofSync\.vecMoveSpeed\.x, ofSync\.vecMoveSpeed\.y, ofSync\.vecMoveSpeed\.z\);',
"""{ float acMx = 0.0f, acMy = 0.0f, acMz = 0.0f;
	bsData.ReadVector(acMx, acMy, acMz);
	memcpy(&ofSync.vecMoveSpeed.x, &acMx, sizeof(float));
	memcpy(&ofSync.vecMoveSpeed.y, &acMy, sizeof(float));
	memcpy(&ofSync.vecMoveSpeed.z, &acMz, sizeof(float)); }""", 'ReadVector onfoot aman')
s = patch(s, r'bsData\.ReadVector\(icSync\.vecMoveSpeed\.x, icSync\.vecMoveSpeed\.y, icSync\.vecMoveSpeed\.z\);',
"""{ float acMx = 0.0f, acMy = 0.0f, acMz = 0.0f;
	bsData.ReadVector(acMx, acMy, acMz);
	memcpy(&icSync.vecMoveSpeed.x, &acMx, sizeof(float));
	memcpy(&icSync.vecMoveSpeed.y, &acMy, sizeof(float));
	memcpy(&icSync.vecMoveSpeed.z, &acMz, sizeof(float)); }""", 'ReadVector incar aman')
wr(p, s)

# 20b. Loop reload di Android untuk pemain PC. Nilai byteWeaponState dari jaringan SA-MP:
#      0=tanpa peluru 1=peluru terakhir 2=masih ada peluru 3=reload. Kode membandingkan dengan enum internal GTA
#      (RELOADING=2), jadi status normal "masih ada peluru" (2) dianggap reload terus.
p = S + '/net/remoteplayer.cpp'
s = rd(p)
s = patch(s, r'if \(paimSync->byteWeaponState == WEAPONSTATE_RELOADING\)\s*\{[^}]*\}\s*else\s*if \(paimSync->byteWeaponState != WEAPONSTATE_FIRING\)\s*pwstWeapon->dwAmmoInClip = \(uint32_t\)paimSync->byteWeaponState;\s*else\s*if \(pwstWeapon->dwAmmoInClip < 2\)\s*pwstWeapon->dwAmmoInClip = 2;',
"""if (pwstWeapon)
	{
		switch (paimSync->byteWeaponState)
		{
			case 3:  if (pwstWeapon->dwState != 2) pwstWeapon->dwState = (eWeaponState)2; break; // reload (enum GTA: RELOADING = 2)
			case 2:  if (pwstWeapon->dwAmmoInClip < 30) pwstWeapon->dwAmmoInClip = 30; break;     // jangan habis di tengah tembakan
			default: pwstWeapon->dwAmmoInClip = (uint32_t)paimSync->byteWeaponState; break;
		}
	}""", 'remote weapon state mapping')
wr(p, s)

# 20c. Penanda versi di log supaya jelas build mana yang berjalan
p = S + '/game/patches.cpp'
s = rd(p)
s = patch(s, r'FLog\("New fps limit = %d", fps\);',
'FLog("New fps limit = %d", fps);\n    FLog("ACRO build %s: limiter ON/OFF = 60, SIGBUS ReadVector, reload fix, damage TAKE", "' + VERSI + '");', 'penanda versi')
wr(p, s)
print('OK  v3.3: SIGBUS ReadVector 32-bit, loop reload pemain PC, penanda versi di log')

# ============================================================ BAGIAN 21 (v3.4)
# 21a. Aim sync keluar: enum internal Android (RELOADING=2) != nilai kabel SA-MP (reload=3, masih ada peluru=2).
#      Dulu: reload dikirim 2, peluru banyak dikirim 1 -> PC melihat karakter Android terus "ngisi peluru".
p = S + '/net/localplayer.cpp'
s = rd(p)
s = patch(s, r'if \(pwstWeapon->dwState == 2\)\s*aimSync\.byteWeaponState = WEAPONSTATE_RELOADING;\s*else\s*aimSync\.byteWeaponState = \(pwstWeapon->dwAmmoInClip > 1\) \? WEAPONSTATE_FIRING : pwstWeapon->dwAmmoInClip;',
"""if (pwstWeapon->dwState == 2)
		aimSync.byteWeaponState = 3; // kabel SA-MP: 3 = reload
	else if (pwstWeapon->dwAmmoInClip > 1)
		aimSync.byteWeaponState = 2; // kabel: 2 = masih ada peluru
	else if (pwstWeapon->dwAmmoInClip == 1)
		aimSync.byteWeaponState = 1; // kabel: 1 = peluru terakhir
	else
		aimSync.byteWeaponState = (pwstWeapon->dwAmmo > 0) ? 2 : 0; // klip 0 tapi masih punya amunisi: jangan dianggap habis""", 'aim sync keluar mapping')
wr(p, s)

# 21b. Tombol mati setelah checkpoint/GPS: flag EnableGameInput(false) bisa tersangkut (keyboard/tablist
#      ditutup lewat jalur lain), baru pulih saat kirim chat (Keyboard::hide -> EnableGameInput(true)).
#      Sekarang dihitung ulang tiap sentuhan dari keadaan UI yang benar-benar tampil.
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'\tif \(pGame->IsGameInputEnabled\(\)\)\n\t\tAND_TouchEvent\(type, num, posX, posY\);',
"""\tif (!pGame->IsGameInputEnabled() && pUI &&
		!pUI->keyboard()->visible() && !pUI->dialog()->visible() && !pUI->playertablist()->visible())
	{
		FLog("Input game tersangkut nonaktif tanpa UI tampil -> dipulihkan");
		pGame->EnableGameInput(true);
	}
	if (pGame->IsGameInputEnabled())
		AND_TouchEvent(type, num, posX, posY);""", 'input game self-heal')
wr(p, s)
print('OK  v3.4: aim sync keluar (reload), input game tersangkut')

# ============================================================ BAGIAN 22 (v3.5)
# 22a. HP kendaraan: nilai di luar 0..1000 (atau NaN) tidak boleh dikirim ke server / diterapkan dari jaringan.
#      Dicatat di log supaya terlihat dari mana angka aneh (mis. 22470) berasal.
p = S + '/net/localplayer.cpp'
s = rd(p)
s = patch(s, r'icSync\.fCarHealth = pVehicle->GetHealth\(\);',
"""{ float acH = pVehicle->GetHealth();
	if (!(acH >= 0.0f && acH <= 5000.0f)) {
		static uint32_t s_acHLog = 0;
		if (GetTickCount() - s_acHLog > 2000) { s_acHLog = GetTickCount(); FLog("HP kendaraan lokal di luar batas: %.1f -> dikoreksi (model=%d)", acH, pVehicle->m_pVehicle ? (int)pVehicle->m_pVehicle->GetModelId() : -1); }
		acH = (acH != acH || acH < 0.0f) ? 0.0f : 1000.0f;
	}
	icSync.fCarHealth = acH; }""", 'hp kendaraan keluar (incar)')
s = patch(s, r'unSync\.fCarHealth = pVehicle->GetHealth\(\);',
'{ float acH = pVehicle->GetHealth(); if (!(acH >= 0.0f && acH <= 5000.0f)) acH = (acH != acH || acH < 0.0f) ? 0.0f : 1000.0f; unSync.fCarHealth = acH; }', 'hp kendaraan keluar (unoccupied)')
wr(p, s)

p = S + '/net/remoteplayer.cpp'
s = rd(p)
s = patch(s, r'm_pCurrentVehicle->SetHealth\(m_icSync\.fCarHealth\);',
'{ float acH = m_icSync.fCarHealth; if (!(acH >= 0.0f && acH <= 5000.0f)) { FLog("HP kendaraan pemain %d di luar batas: %.1f", (int)m_PlayerID, acH); acH = (acH != acH || acH < 0.0f) ? 0.0f : 1000.0f; } m_pCurrentVehicle->SetHealth(acH); }', 'hp kendaraan masuk (driver)')
s = patch(s, r'm_pCurrentVehicle->SetHealth\(picSync->fCarHealth\);',
'{ float acH = picSync->fCarHealth; if (!(acH >= 0.0f && acH <= 5000.0f)) acH = (acH != acH || acH < 0.0f) ? 0.0f : 1000.0f; m_pCurrentVehicle->SetHealth(acH); }', 'hp kendaraan masuk (penumpang)')
# 22b. Diagnosa miring kendaraan: catat arah setir PC vs kemiringan matriks yang diterapkan (1x/detik)
s = patch(s, r'm_icSync\.quat\.GetMatrix\(&matVehicle\);\n',
"""m_icSync.quat.GetMatrix(&matVehicle);
			{ static uint32_t s_acRollLog = 0; if (GetTickCount() - s_acRollLog > 1000 && m_icSync.lrAnalog) { s_acRollLog = GetTickCount();
			  FLog("ROLL pemain=%d model=%d setir=%d right.z=%.3f up.z=%.3f at.z=%.3f", (int)m_PlayerID, m_pCurrentVehicle->m_pVehicle ? (int)m_pCurrentVehicle->m_pVehicle->GetModelId() : -1, (int)(int16_t)m_icSync.lrAnalog, matVehicle.right.z, matVehicle.up.z, matVehicle.at.z); } }
""", 'diagnosa roll')
wr(p, s)
print('OK  v3.5: clamp HP kendaraan + log diagnosa roll')

# ============================================================ BAGIAN 23 (v3.6)
# Font simbol (Webdings / Wingdings / Wingdings 2,3 / Symbol) untuk material text (stiker).
# Font dibaca dari folder HP: <files>/fonts/ dan <files>/SAMP/fonts/ (tidak perlu masuk APK).
# 23a. stb_truetype: terima cmap Microsoft "Symbol" (encoding 0); kode huruf dipetakan ke U+F0xx.
p = S + '/vendor/imgui/imstb_truetype.h'
s = rd(p)
s = patch(s, r'(case STBTT_MS_EID_UNICODE_BMP:\s*case STBTT_MS_EID_UNICODE_FULL:)(\s*// MS/Unicode)',
          '\\1\n               case 0: /* MS Symbol (Webdings/Wingdings) */\\2', 'stb cmap symbol') if False else s
s = s.replace('               case STBTT_MS_EID_UNICODE_BMP:\n               case STBTT_MS_EID_UNICODE_FULL:\n                  // MS/Unicode',
              '               case 0: /* MS Symbol: Webdings/Wingdings */\n               case STBTT_MS_EID_UNICODE_BMP:\n               case STBTT_MS_EID_UNICODE_FULL:\n                  // MS/Unicode', 1)
if 'MS Symbol: Webdings' not in s:
    s = s.replace('               case STBTT_MS_EID_UNICODE_BMP:\r\n               case STBTT_MS_EID_UNICODE_FULL:\r\n                  // MS/Unicode',
                  '               case 0: /* MS Symbol: Webdings/Wingdings */\r\n               case STBTT_MS_EID_UNICODE_BMP:\r\n               case STBTT_MS_EID_UNICODE_FULL:\r\n                  // MS/Unicode', 1)
assert 'MS Symbol: Webdings' in s, 'stb cmap symbol tidak ketemu'
wr(p, s)

# 23b. imguiwrapper: muat font simbol dari folder HP ke atlas
p = S + '/gui/imguiwrapper.cpp'
s = rd(p)
SYM = r'''
#include <dirent.h>
#include <unordered_map>
#include <algorithm>
// ---- ACRO: font simbol untuk material text ----
std::unordered_map<std::string, ImFont*> g_acroSymFonts;
static std::string AcroFontKey(const char* n)
{
	std::string k;
	for (; n && *n; ++n) { char c = (char)tolower((unsigned char)*n); if (isalnum((unsigned char)c)) k += c; }
	size_t pos;
	while ((pos = k.find("wingdings")) != std::string::npos) k.replace(pos, 9, "wingding");
	if (k.size() > 3 && k.compare(k.size() - 3, 3, "ttf") == 0) k.erase(k.size() - 3);
	return k;
}
ImFont* AcroFindSymbolFont(const char* name)
{
	if (!name || !*name) return nullptr;
	auto it = g_acroSymFonts.find(AcroFontKey(name));
	return it == g_acroSymFonts.end() ? nullptr : it->second;
}
static void AcroLoadSymbolFonts(ImGuiIO& io)
{
	static const ImWchar symRanges[] = { 0x0020, 0x00FF, 0xF020, 0xF0FF, 0 };
	const char* subdirs[] = { "fonts/", "SAMP/fonts/" };
	for (const char* sub : subdirs)
	{
		std::string dir = std::string(g_pszStorage) + sub;
		DIR* d = opendir(dir.c_str());
		if (!d) { FLog("Font simbol: folder tidak ada: %s", dir.c_str()); continue; }
		while (struct dirent* e = readdir(d))
		{
			std::string fn = e->d_name;
			std::string low = fn; std::transform(low.begin(), low.end(), low.begin(), ::tolower);
			if (low.size() < 5 || low.compare(low.size() - 4, 4, ".ttf") != 0) continue;
			if (low.find("webding") == std::string::npos && low.find("wingding") == std::string::npos && low.find("symbol") == std::string::npos) continue;
			std::string key = AcroFontKey(fn.c_str());
			if (g_acroSymFonts.count(key)) continue;
			ImFontConfig cfg; cfg.OversampleH = 1; cfg.OversampleV = 1;
			ImFont* f = io.Fonts->AddFontFromFileTTF((dir + fn).c_str(), UISettings::fontSize(), &cfg, symRanges);
			FLog("Font simbol: %s -> kunci '%s' %s", (dir + fn).c_str(), key.c_str(), f ? "OK" : "GAGAL");
			if (f) g_acroSymFonts[key] = f;
		}
		closedir(d);
	}
}
'''
s = patch(s, r'(bool ImGuiWrapper::initialize\(\))', SYM + '\n\\1', 'sym fonts helper') if False else s
idx = s.index('bool ImGuiWrapper::initialize()')
s = s[:idx] + SYM + '\n' + s[idx:]
s = patch(s, r'(\tcreateFontTexture\(\);\n)', '\tAcroLoadSymbolFonts(io);\n\\1', 'sym fonts load', count=1) if False else s
assert s.count('\tcreateFontTexture();\n') >= 1
k = s.index('\tcreateFontTexture();\n', idx)
s = s[:k] + '\tAcroLoadSymbolFonts(io);\n' + s[k:]
wr(p, s)

# 23c. renderer: bisa tukar font sementara
p = S + '/gui/imguirenderer.h'
s = rd(p)
assert '\nprivate:\n\t// low-level' in s
s = s.replace('\nprivate:\n\t// low-level', '\n\tImFont* font() const { return m_font; }\n\tvoid setFont(ImFont* f) { if (f) m_font = f; }\n\nprivate:\n\t// low-level', 1)
wr(p, s)

# 23d. CObject: simpan nama font per material
p = S + '/game/object.h'
s = rd(p)
assert '\tchar* m_szMaterialText[16];' in s
s = s.replace('\tchar* m_szMaterialText[16];', '\tchar* m_szMaterialText[16];\n\tchar m_szAcroFont[16][48];', 1)
wr(p, s)
p = S + '/game/object.cpp'
s = rd(p)
s = patch(s, r'(\tstrcpy\(m_szMaterialText\[index\], text\);)',
          '\\1\n\tstrncpy(m_szAcroFont[index], fontname ? fontname : "", 47); m_szAcroFont[index][47] = 0;', 'object simpan font') if False else s
k = s.index('\tstrcpy(m_szMaterialText[index], text);')
s = s[:k] + '\tstrcpy(m_szMaterialText[index], text);\n\tstrncpy(m_szAcroFont[index], fontname ? fontname : "", 47); m_szAcroFont[index][47] = 0;' + s[k + len('\tstrcpy(m_szMaterialText[index], text);'):]
k = s.index('\t\t\tm_iMaterialFontSize[i]*=0.75f;')
s = s[:k] + '\t\t\textern const char* g_acroCurMatFont; g_acroCurMatFont = m_szAcroFont[i];\n' + s[k:]
wr(p, s)

# 23e. Render: pakai font simbol + ubah ASCII -> U+F0xx
p = S + '/game/materialtextgenerator.cpp'
s = rd(p)
s = s.replace('extern UI* pUI;', 'extern UI* pUI;\nconst char* g_acroCurMatFont = "";\nextern ImFont* AcroFindSymbolFont(const char* name);', 1)
k = s.index('\t\tconst char* info = infoStr.c_str();')
s = s[:k] + '''		ImFont* acroSym = AcroFindSymbolFont(g_acroCurMatFont);
		static std::string s_acroLastFont;
		if (s_acroLastFont != g_acroCurMatFont) { s_acroLastFont = g_acroCurMatFont; FLog("MaterialText font='%s' simbol=%d", g_acroCurMatFont, acroSym ? 1 : 0); }
		if (acroSym && text)
		{
			std::string u;
			size_t n = strlen(text);
			for (size_t i = 0; i < n; ++i)
			{
				unsigned char c = (unsigned char)text[i];
				if (c == '{' && i + 7 < n && text[i + 7] == '}') { u.append(text + i, 8); i += 7; continue; }
				if (c < 0x20) { u += (char)c; continue; }
				unsigned cp = 0xF000 + c;
				u += (char)(0xE0 | (cp >> 12)); u += (char)(0x80 | ((cp >> 6) & 0x3F)); u += (char)(0x80 | (cp & 0x3F));
			}
			infoStr = u;
		}
		ImFont* acroOldFont = pUI->renderer()->font();
		if (acroSym) pUI->renderer()->setFont(acroSym);
		const char* info = infoStr.c_str();''' + s[k + len('\t\tconst char* info = infoStr.c_str();'):]
k = s.index('\t\tpUI->renderer()->drawText(text_pos, font_color, info, false, font_size);')
ln = '\t\tpUI->renderer()->drawText(text_pos, font_color, info, false, font_size);'
s = s[:k] + ln + '\n\t\tpUI->renderer()->setFont(acroOldFont);' + s[k + len(ln):]
wr(p, s)
print('OK  v3.6: font simbol (Webdings/Wingdings) dibaca dari folder HP')

# ============================================================ BAGIAN 24 (v3.7)
# Font simbol TIDAK boleh ikut atlas utama: atlas membesar -> UV teks chat/UI rusak (teks acak-acakan).
# Dibuat atlas terpisah + tekstur sendiri; hanya dipakai saat menggambar material text bertema simbol.
p = S + '/gui/imguiwrapper.cpp'
s = rd(p)
assert 'io.Fonts->AddFontFromFileTTF((dir + fn).c_str()' in s
s = s.replace('io.Fonts->AddFontFromFileTTF((dir + fn).c_str()', 'AcroSymAtlas()->AddFontFromFileTTF((dir + fn).c_str()', 1)
s = s.replace('static void AcroLoadSymbolFonts(ImGuiIO& io)\n{',
'''static ImFontAtlas* AcroSymAtlas() { static ImFontAtlas* a = new ImFontAtlas(); return a; }
static void AcroBuildSymAtlas()
{
	ImFontAtlas* a = AcroSymAtlas();
	if (g_acroSymFonts.empty()) return;
	unsigned char* pxs; int width, height, bpp;
	a->GetTexDataAsRGBA32(&pxs, &width, &height, &bpp);
	RwImage* img = RwImageCreate(width, height, bpp * 8);
	if (!img) return;
	RwImageAllocatePixels(img);
	RwUInt8* px = img->cpPixels;
	for (int y = 0; y < img->height; y++) { memcpy((void*)px, pxs + img->stride * y, img->stride); px += img->stride; }
	RwInt32 w, h, d, flags;
	RwImageFindRasterFormat(img, rwRASTERTYPETEXTURE, &w, &h, &d, &flags);
	RwRaster* r = RwRasterCreate(w, h, d, flags);
	if (r) { r = RwRasterSetFromImage(r, img); a->TexID = (ImTextureID)r; FLog("Atlas font simbol: %dx%d", width, height); }
	RwImageDestroy(img);
}
static void AcroLoadSymbolFonts(ImGuiIO& io)
{''', 1)
k = s.index('\t\tclosedir(d);\n\t}\n}', s.index('static void AcroLoadSymbolFonts'))
s = s[:k] + '\t\tclosedir(d);\n\t}\n\tAcroBuildSymAtlas();\n}' + s[k + len('\t\tclosedir(d);\n\t}\n}'):]
wr(p, s)

p = S + '/game/materialtextgenerator.cpp'
s = rd(p)
a = '\t\tif (acroSym) pUI->renderer()->setFont(acroSym);'
assert a in s
s = s.replace(a, a + '\n\t\tif (acroSym) ImGui::GetBackgroundDrawList()->PushTextureID(acroSym->ContainerAtlas->TexID);', 1)
b = '\t\tpUI->renderer()->setFont(acroOldFont);'
assert b in s
s = s.replace(b, '\t\tif (acroSym) ImGui::GetBackgroundDrawList()->PopTextureID();\n' + b, 1)
wr(p, s)
print('OK  v3.7: font simbol pakai atlas terpisah (teks chat tidak rusak lagi)')

# ============================================================ BAGIAN 25 (v3.8)
# 25a. Memori streaming model cuma 50 MB (lihat log "STREAM: terpakai .. / tersedia 50 MB").
#      Map berat (GTA Central) membuat game membuang model terus -> bangunan/map hilang & FPS naik-turun.
#      Dinaikkan sesuai RAM HP: RAM/10, dibatasi 96..384 MB (9T ~ 384 MB, 6A ~ 190 MB).
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'void Render2dStuff\(\)\n\{\n',
"""void Render2dStuff()
{
    {
        static size_t s_acroStreamTarget = 0;
        static bool s_acroStreamOff = false;
        if (!s_acroStreamTarget)
        {
            size_t total = (size_t)sysconf(_SC_PHYS_PAGES) * (size_t)sysconf(_SC_PAGESIZE);
            s_acroStreamTarget = total / 10;
            if (s_acroStreamTarget < (96u << 20)) s_acroStreamTarget = (96u << 20);
            if (s_acroStreamTarget > (384u << 20)) s_acroStreamTarget = (384u << 20);
            { char pth[256]; snprintf(pth, sizeof pth, "%sSAMP/settings.ini", g_pszStorage);
              if (FILE* f = fopen(pth, "r")) { char ln[160]; int v; while (fgets(ln, sizeof ln, f)) if (sscanf(ln, " StreamMB = %d", &v) == 1) { s_acroStreamOff = (v <= 0); if (v > 0) s_acroStreamTarget = (size_t)v << 20; } fclose(f); } }
            FLog("STREAM: RAM %zu MB -> batas memori streaming %zu MB%s", total >> 20, s_acroStreamTarget >> 20, s_acroStreamOff ? " (DIMATIKAN lewat settings.ini)" : "");
        }
        if (!s_acroStreamOff && CStreaming::ms_memoryAvailable < s_acroStreamTarget) CStreaming::ms_memoryAvailable = s_acroStreamTarget;
    }
""", 'streaming memori naik')
if '#include <unistd.h>' not in s:
    s = s.replace('#include "../main.h"', '#include <unistd.h>\n#include "../main.h"', 1)
wr(p, s)

# 25b. Buang log debug per-langkah di MaterialTextGenerator::Generate (9 baris log per stiker = lambat)
import re as _re
p = S + '/game/materialtextgenerator.cpp'
s = rd(p)
s, n = _re.subn(r'[ \t]*FLog\("MaterialTextGenerator::Generate\d*"\);\r?\n', '', s)
assert n >= 5, 'log generate tidak ketemu'
wr(p, s)
print('OK  v3.8: memori streaming naik (map hilang), log stiker dibuang')

# ============================================================ BAGIAN 26 (v3.9)
# 26a. SUARA VOICE: audio stream (musik) menginisialisasi BASS lebih dulu -> BASS_Init milik voice gagal
#      (error 14 = sudah aktif) -> modul voice menganggap gagal dan tidak pernah memutar suara.
#      Sekarang: stream memakai flag 3D yang sama, dan voice menerima error 14 sebagai "sudah siap".
p = S + '/voice_new/Playback.cpp'
s = rd(p)
s = patch(s, r'if\(BASS_Init\(-1, SV::kFrequency, BASS_DEVICE_MONO \| BASS_DEVICE_3D, nullptr, nullptr\) == 0\)\n    \{',
"""if(BASS_Init(-1, SV::kFrequency, BASS_DEVICE_MONO | BASS_DEVICE_3D, nullptr, nullptr) == 0 && BASS_ErrorGetCode() != BASS_ERROR_ALREADY)
    {
        FLog("[sv:err] BASS_Init voice gagal: %d", BASS_ErrorGetCode());""", 'voice bass init')
s = patch(s, r'LogVoice\("\[sv:dbg:playback:bassinithook\] : module loaded"\);',
          'LogVoice("[sv:dbg:playback:bassinithook] : module loaded"); FLog("[sv] voice playback siap");', 'voice siap log')
wr(p, s)

# 26b. Diagnosa memori HP di baris STREAM (RAM bebas dari /proc/meminfo) untuk melacak tekstur putih/abu-abu
p = S + '/game/hooks.cpp'
s = rd(p)
k = s.index('FLog("STREAM: terpakai')
e = s.index('\n', k)
s = s[:e+1] + """            { FILE* acroMf = fopen("/proc/meminfo", "r"); if (acroMf) { char ln[128]; long acroAvail = -1; while (fgets(ln, sizeof ln, acroMf)) if (sscanf(ln, "MemAvailable: %ld kB", &acroAvail) == 1) break; fclose(acroMf); FLog("MEM: RAM bebas %ld MB", acroAvail / 1024); } }
""" + s[e+1:]
wr(p, s)
print('OK  v3.9: voice BASS_Init, diagnosa RAM')

# ============================================================ BAGIAN 27 (v4.0)
# Jarak pandang (far clip) dibatasi: map besar + LOD jauh = berat di GPU Adreno 610 dan tekstur LOD putih.
# Bisa diatur lewat <files>/SAMP/settings.ini  ->  FarClip=450   (0 = tidak dibatasi). Default 450 m.
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'void InstallSpecialHooks\(\)\n\{\n    InjectHooks\(\);\n',
"""static RwCamera* (*acroRwCameraSetFarClipPlane)(RwCamera*, RwReal) = nullptr;
static float g_acroFarLimit = 450.0f;
static RwCamera* acroRwCameraSetFarClipPlane_hook(RwCamera* cam, RwReal farClip)
{
    static float s_maxSeen = 0;
    if (farClip > s_maxSeen) { s_maxSeen = farClip; FLog("FARCLIP: game minta %.0f m (batas client %.0f m)", farClip, g_acroFarLimit); }
    if (g_acroFarLimit > 0.0f && farClip > g_acroFarLimit) farClip = g_acroFarLimit;
    return acroRwCameraSetFarClipPlane(cam, farClip);
}

void InstallSpecialHooks()
{
    InjectHooks();

    {
        char acroPath[256];
        snprintf(acroPath, sizeof(acroPath), "%sSAMP/settings.ini", g_pszStorage);
        if (FILE* acroF = fopen(acroPath, "r"))
        {
            char ln[160];
            while (fgets(ln, sizeof ln, acroF)) { float v; if (sscanf(ln, " FarClip = %f", &v) == 1) g_acroFarLimit = v; }
            fclose(acroF);
        }
        FLog("FARCLIP: batas jarak pandang = %.0f m (0 = bebas)", g_acroFarLimit);
        CHook::InlineHook(g_libGTASA + (VER_x32 ? 0x001D5ACC + 1 : 0x26D034), &acroRwCameraSetFarClipPlane_hook, &acroRwCameraSetFarClipPlane);
    }
""", 'far clip hook')
wr(p, s)
print('OK  v4.0: batas jarak pandang (FarClip) lewat settings.ini')

# ============================================================ BAGIAN 28 (v4.1)
# 28a. Profiler render: ukur waktu fungsi-fungsi berat game per 5 detik (baris "RENDER 5dtk: ..." di log).
#      Supaya terlihat apa yang makan ~40 ms/frame (HUD+UI+NET hanya ~5 ms).
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'void Render2dStuff\(\)\n\{\n',
'''#include <time.h>
#include <dlfcn.h>
struct AcroProfSlot { const char* name; double ms; int calls; void* orig; };
static AcroProfSlot g_acroProf[7] = { {"NonRoad"}, {"RoadsBld"}, {"RenderList"}, {"PreRender"}, {"GameProc"}, {"Streaming"}, {"WorldProc"} };
static inline double acroNow() { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec * 1000.0 + ts.tv_nsec / 1e6; }
#define ACRO_PROF_FN(I) static void acroProfFn##I() { double t = acroNow(); ((void(*)())g_acroProf[I].orig)(); g_acroProf[I].ms += acroNow() - t; g_acroProf[I].calls++; }
ACRO_PROF_FN(1) ACRO_PROF_FN(2) ACRO_PROF_FN(3) ACRO_PROF_FN(4) ACRO_PROF_FN(5) ACRO_PROF_FN(6)
void Render2dStuff()
{
''', 'profiler struct')
s = patch(s, r'\n\tCRenderer_RenderEverythingBarRoads\(\);\n',
"""
	{ double acroT = acroNow(); CRenderer_RenderEverythingBarRoads(); g_acroProf[0].ms += acroNow() - acroT; g_acroProf[0].calls++; }
""", 'profiler nonroad')
# pasang hook tambahan (dlsym, dilewati kalau simbol tidak ada)
s = patch(s, r'        FLog\("FARCLIP: batas jarak pandang',
"""        {
            static void (*fns[7])() = { nullptr, acroProfFn1, acroProfFn2, acroProfFn3, acroProfFn4, acroProfFn5, acroProfFn6 };
            static const char* syms[7] = { nullptr, "_ZN9CRenderer21RenderRoadsAndBuildingsEv", "_ZN9CRenderer13ConstructRenderListEv",
                "_ZN9CRenderer9PreRenderEv", "_ZN5CGame7ProcessEv", "_ZN10CStreaming6UpdateEv", "_ZN6CWorld7ProcessEv" };
            for (int i = 1; i < 7; i++)
            {
                void* a = dlsym(CHook::lib, syms[i]);
                if (a) CHook::InlineHook((uintptr_t)a, fns[i], (void**)&g_acroProf[i].orig);
                FLog("PROFIL render: %s %s", syms[i], a ? "dipasang" : "TIDAK ADA");
            }
        }
        FLog("FARCLIP: batas jarak pandang""", 'profiler pasang')
# cetak tiap 5 detik di samping baris MEM
k = s.index('FLog("MEM: RAM bebas')
e = s.index('\n', k)
s = s[:e+1] + """            { char rb[256]; int n = snprintf(rb, sizeof rb, "RENDER 5dtk:");
              for (int i = 0; i < 7; i++) { if (g_acroProf[i].calls) n += snprintf(rb + n, sizeof rb - n, " %s=%.0fms/%dx", g_acroProf[i].name, g_acroProf[i].ms, g_acroProf[i].calls); g_acroProf[i].ms = 0; g_acroProf[i].calls = 0; }
              FLog("%s", rb); }
""" + s[e+1:]
wr(p, s)

# 28b. Voice: catat kiriman keepalive UDP & tidak adanya pluginInit (server tidak membalas)
p = S + '/voice_new/Network.cpp'
s = rd(p)
s = patch(s, r'send\(Network::socketHandle, reinterpret_cast<const char \*>\(&keepAlivePacket\),\n\s*sizeof\(keepAlivePacket\), NULL\);',
"""{
                static int s_acroKa = 0;
                const auto kaRes = send(Network::socketHandle, reinterpret_cast<const char *>(&keepAlivePacket), sizeof(keepAlivePacket), NULL);
                if (s_acroKa < 3 || (curStatus != ConnectionStatus::Connected && (s_acroKa % 20) == 0))
                    FLog("[sv] keepalive UDP #%d hasil=%d errno=%d status=%d (belum Connected = server belum membalas pluginInit)", s_acroKa, (int)kaRes, kaRes < 0 ? errno : 0, (int)curStatus);
                s_acroKa++;
            }""", 'voice keepalive log')
if '#include <errno.h>' not in s:
    s = '#include <errno.h>\n' + s
wr(p, s)
print('OK  v4.1: profiler render, log voice keepalive, StaticShadows default ON')

# ============================================================ BAGIAN 29 (v4.3)
# Loading screen jangan diberati: batas memori streaming baru dinaikkan SETELAH pemain masuk server
# (GAMESTATE_CONNECTED). Saat loading nilai asli game (50 MB) tetap dipakai -> loading cepat seperti dulu.
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'if \(!s_acroStreamOff && CStreaming::ms_memoryAvailable < s_acroStreamTarget\) CStreaming::ms_memoryAvailable = s_acroStreamTarget;',
"""if (!s_acroStreamOff && pNetGame && pNetGame->GetGameState() == GAMESTATE_CONNECTED && CStreaming::ms_memoryAvailable < s_acroStreamTarget) CStreaming::ms_memoryAvailable = s_acroStreamTarget;""", 'streaming naik hanya saat in-game')
wr(p, s)
print('OK  v4.3: streaming naik hanya setelah connected')

# ============================================================ BAGIAN 30 (v4.4)
# PENYEBAB LOADING MACET: pemasangan hook profiler (InlineHook ke CRenderer/CGame/CStreaming/CWorld lewat dlsym,
# v4.1) menggantung tepat setelah log "FARCLIP: game minta" -> game tidak pernah sampai "Loading AFK icon".
# Hook tambahan itu dibuang total (profiler cukup memakai pengukur NonRoad yang sudah ada).
p = S + '/game/hooks.cpp'
s = rd(p)
a = s.index('            static void (*fns[7])() = { nullptr, acroProfFn1')
a = s.rindex('        {\n', 0, a)
b = s.index('        FLog("FARCLIP: batas jarak pandang')
s = s[:a] + s[b:]
wr(p, s)
print('OK  v4.4: hook profiler yang bikin loading macet dibuang')

# ============================================================ BAGIAN 31 (v4.5)
# Diagnosa FPS rendah: apakah CPU-bound, GPU-bound, atau HP kepanasan (throttle)?
# Tiap 5 detik catat: waktu CPU thread render vs waktu dinding, suhu zona termal, frekuensi tiap core CPU, clock/beban GPU Adreno.
p = S + '/game/hooks.cpp'
s = rd(p)
k = s.index('FLog("MEM: RAM bebas')
e = s.index('\n', k)
s = s[:e+1] + """            {
                static double acroCpuPrev = 0, acroWallPrev = 0;
                struct timespec ct, wt; clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ct); clock_gettime(CLOCK_MONOTONIC, &wt);
                double cpuMs = ct.tv_sec * 1000.0 + ct.tv_nsec / 1e6, wallMs = wt.tv_sec * 1000.0 + wt.tv_nsec / 1e6;
                char tb[512]; int tn = snprintf(tb, sizeof tb, "TERMAL: CPU thread render %.0f%% dari waktu dinding |", acroWallPrev > 0 ? (cpuMs - acroCpuPrev) * 100.0 / (wallMs - acroWallPrev) : 0.0);
                acroCpuPrev = cpuMs; acroWallPrev = wallMs;
                for (int z = 0; z < 40 && tn < 300; z++) {
                    char pa[96], ty[40] = "", tv[24] = "";
                    snprintf(pa, sizeof pa, "/sys/class/thermal/thermal_zone%d/type", z);
                    FILE* f = fopen(pa, "r"); if (!f) continue; if (fgets(ty, sizeof ty, f)) {} fclose(f);
                    snprintf(pa, sizeof pa, "/sys/class/thermal/thermal_zone%d/temp", z);
                    f = fopen(pa, "r"); if (!f) continue; if (fgets(tv, sizeof tv, f)) {} fclose(f);
                    ty[strcspn(ty, "\\n")] = 0; long t = atol(tv); if (t > 1000) t /= 1000;
                    if (strstr(ty, "cpu") || strstr(ty, "gpu") || strstr(ty, "battery") || strstr(ty, "skin") || strstr(ty, "xo")) tn += snprintf(tb + tn, sizeof tb - tn, " %s=%ldC", ty, t);
                }
                FLog("%s", tb);
                char fb[256]; int fn = snprintf(fb, sizeof fb, "FREKUENSI MHz:");
                for (int c = 0; c < 8; c++) { char pa[96], v[24] = ""; snprintf(pa, sizeof pa, "/sys/devices/system/cpu/cpu%d/cpufreq/scaling_cur_freq", c);
                    FILE* f = fopen(pa, "r"); if (!f) continue; if (fgets(v, sizeof v, f)) {} fclose(f); fn += snprintf(fb + fn, sizeof fb - fn, " c%d=%ld", c, atol(v) / 1000); }
                { const char* gp[] = { "/sys/class/kgsl/kgsl-3d0/gpuclk", "/sys/class/kgsl/kgsl-3d0/devfreq/cur_freq", "/sys/class/kgsl/kgsl-3d0/gpu_busy_percentage" };
                  const char* gn[] = { "gpuclk", "gpufreq", "gpubusy" };
                  for (int g = 0; g < 3; g++) { char v[40] = ""; FILE* f = fopen(gp[g], "r"); if (!f) continue; if (fgets(v, sizeof v, f)) {} fclose(f); v[strcspn(v, "\\n")] = 0; fn += snprintf(fb + fn, sizeof fb - fn, " %s=%s", gn[g], v); } }
                FLog("%s", fb);
            }
""" + s[e+1:]
wr(p, s)
print('OK  v4.5: diagnosa termal/CPU/GPU')

# ============================================================ BAGIAN 32 (v4.6)
# Bukti dari log v4.5 (9T, GTA Central, StreamMB=0): tiap kali memori streaming terpakai mendekati batas 50 MB
# (>= 45 MB) frame rata-rata 95 ms dan CPU thread render 83% (game membuang + memuat ulang model terus -> hitch);
# di bawah 45 MB rata-rata 29 ms. Jadi batas 50 MB memang terlalu kecil untuk map berat.
# Default sekarang: RAM/10 dibatasi 96..192 MB (bukan 384 MB yang dulu dicurigai), tetap hanya setelah connected.
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'if \(s_acroStreamTarget > \(384u << 20\)\) s_acroStreamTarget = \(384u << 20\);',
          'if (s_acroStreamTarget > (192u << 20)) s_acroStreamTarget = (192u << 20);', 'streaming default maks 192')
wr(p, s)
print('OK  v4.6: batas streaming default 96..192 MB')

# ============================================================ BAGIAN 33 (v4.7)
# PENYEBAB LAG SAAT RAMAI (log v4.6, server UIF /ds1): CStreaming::TryLoadModel memblokir game thread.
# Setelah RequestModel + LoadAllRequestedModels, bila model belum siap ia tidur 100 ms per putaran. Tiap skin/kendaraan
# pemain baru yang muncul (CRemotePlayer::Spawn) yang modelnya belum dimuat = minimal 100 ms game membeku
# (62 kali di log 3,5 menit; tiap putaran juga menulis 5 baris log). Sekarang: cek tiap 3 ms (batas total tetap 3 dtk), log dibuang.
p = S + '/game/Streaming.cpp'
s = rd(p)
a = s.index('bool CStreaming::TryLoadModel(int modelId) {')
b = s.index('// Finishes loading all channels.')
s = s[:a] + """bool CStreaming::TryLoadModel(int modelId) {
    if(!CStreaming::GetInfo(modelId).IsLoaded()) {
        CStreaming::RequestModel(modelId, STREAMING_GAME_REQUIRED | STREAMING_KEEP_IN_MEMORY);
        CStreaming::LoadAllRequestedModels(false);
        uint32 count = 0;
        while (!CStreaming::GetInfo(modelId).IsLoaded()) {
            count++;
            std::this_thread::sleep_for(std::chrono::milliseconds(3));

            if (count > 1000) { // total tunggu maks ~3 dtk seperti dulu (30 x 100 ms)
                pUI->chat()->addDebugMessage("{ff0000} Error loading model %d", modelId);
                return false;
            }
        }
    }
    return true;
}

""" + s[b:]
wr(p, s)
print('OK  v4.7: TryLoadModel tidak lagi tidur 100 ms per putaran')

# ============================================================ BAGIAN 34 (v4.8)
# Log v4.7: drop 10 FPS (100 ms/frame, CPU render 80%) terjadi stabil TANPA ada pemain/kendaraan baru muncul, dan HUD+UI+NET
# hanya ~8 ms. Jadi 90 ms habis di kode game/driver. Pemasangan hook profiler dulu menggantung, jadi di sini dipakai
# SAMPLING (tanpa hook): timer POSIX 4 ms mengirim SIGPROF ke thread render, handler hanya mencatat PC; tiap 5 dtk PC
# dikelompokkan per library dan per fungsi (dladdr) -> baris "SAMPEL lib:" dan "SAMPEL fungsi:" di log.
p = S + '/game/hooks.cpp'
s = rd(p)
SAMP = """#include <signal.h>
#include <thread>
#include <ucontext.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <map>
#include <string>
#include <algorithm>
#include <vector>
static volatile uintptr_t g_acroSamp[4096];
static volatile int g_acroSampN = 0;
static void acroSampHandler(int, siginfo_t*, void* ucv)
{
    ucontext_t* uc = (ucontext_t*)ucv;
#if defined(__aarch64__)
    uintptr_t pc = (uintptr_t)uc->uc_mcontext.pc;
#else
    uintptr_t pc = (uintptr_t)uc->uc_mcontext.arm_pc;
#endif
    int n = g_acroSampN;
    if (n < 4096) { g_acroSamp[n] = pc; g_acroSampN = n + 1; }
}
static void acroSampStart()
{
    struct sigaction sa; memset(&sa, 0, sizeof sa);
    sa.sa_sigaction = acroSampHandler; sa.sa_flags = SA_SIGINFO | SA_RESTART;
    sigaction(SIGPROF, &sa, nullptr);
    pid_t tid = (pid_t)syscall(__NR_gettid), pidv = getpid();
    std::thread([pidv, tid]() {
        // thread pengirim: tiap 4 ms kirim SIGPROF ke thread render (tanpa timer_create agar aman di semua API level)
        for (;;) { usleep(8000); syscall(__NR_tgkill, pidv, tid, SIGPROF); }
    }).detach();
    FLog("SAMPEL: sampler PC thread render aktif (8 ms)");
}
static void acroSampReport()
{
    int n = g_acroSampN; if (n > 4096) n = 4096;
    static uintptr_t snap[4096];
    for (int i = 0; i < n; i++) snap[i] = g_acroSamp[i];
    g_acroSampN = 0;
    if (n < 20) return;
    std::map<std::string, int> libs, funcs;
    for (int i = 0; i < n; i++)
    {
        Dl_info di; memset(&di, 0, sizeof di);
        std::string lib = "?", fn;
        if (dladdr((void*)snap[i], &di) && di.dli_fname)
        {
            const char* b = strrchr(di.dli_fname, '/'); lib = b ? b + 1 : di.dli_fname;
            char tmp[160];
            if (di.dli_sname) snprintf(tmp, sizeof tmp, "%s!%s+0x%lx", lib.c_str(), di.dli_sname, (unsigned long)(snap[i] - (uintptr_t)di.dli_saddr));
            else snprintf(tmp, sizeof tmp, "%s+0x%lx", lib.c_str(), (unsigned long)((snap[i] - (uintptr_t)di.dli_fbase) & ~0xFFFul));
            fn = tmp;
            if (di.dli_sname) { snprintf(tmp, sizeof tmp, "%s!%s", lib.c_str(), di.dli_sname); fn = tmp; }
        }
        else { char tmp[40]; snprintf(tmp, sizeof tmp, "?0x%lx", (unsigned long)(snap[i] & ~0xFFFFul)); fn = tmp; }
        libs[lib]++; funcs[fn]++;
    }
    auto top = [&](std::map<std::string, int>& m, const char* tag, int cnt) {
        std::vector<std::pair<int, std::string>> v;
        for (auto& kv : m) v.push_back({ kv.second, kv.first });
        std::sort(v.begin(), v.end(), [](const std::pair<int, std::string>& a, const std::pair<int, std::string>& b) { return a.first > b.first; });
        char ln[512]; int l = snprintf(ln, sizeof ln, "%s n=%d:", tag, n);
        for (int i = 0; i < (int)v.size() && i < cnt; i++) l += snprintf(ln + l, sizeof ln - l, " %s=%d%%", v[i].second.c_str(), v[i].first * 100 / n);
        FLog("%s", ln);
    };
    top(libs, "SAMPEL lib", 6);
    top(funcs, "SAMPEL fungsi", 7);
}
void Render2dStuff()
{
    static bool s_acroSampOn = false;
    if (!s_acroSampOn) { s_acroSampOn = true; acroSampStart(); }
"""
s = patch(s, r'\nvoid Render2dStuff\(\)\n\{\n', '\n' + SAMP, 'sampler define')
s = patch(s, r'(FLog\("%s", fb\);\n            \})\n', 'FLog("%s", fb);\n                acroSampReport();\n            }\n', 'sampler report')
if '#include <dlfcn.h>' not in s:
    s = '#include <dlfcn.h>\n#include <errno.h>\n#include <string.h>\n' + s
wr(p, s)
print('OK  v4.8: sampler PC thread render (tanpa hook)')

# ============================================================ BAGIAN 35 (v4.9)
# 35a. Log v4.8: saat FPS jatuh ke 5-8 FPS, 60-68% waktu thread render ada di libsamp.so (kode client sendiri), terpusat di 2 titik
#      (offset ~0x134000 dan ~0x17e000). libsamp di-strip dan visibility hidden sehingga dladdr tidak bisa memberi nama.
#      Sekarang simbol diekspor (visibility default, tanpa -s) supaya baris "SAMPEL fungsi" menyebut nama fungsinya.
p = S + '/CMakeLists.txt'
with open(p, encoding='utf-8', newline='') as f:
    s = f.read()
old = '-w -s -g -fvisibility=hidden'
assert s.count(old) == 1, 'PATCH GAGAL [cmake flags]'
s = s.replace(old, '-w -g -fvisibility=default')
with open(p, 'w', encoding='utf-8', newline='') as f:
    f.write(s)

# 35b. Versi protokol: client SELALU mengirim NETGAME_VERSION 4057 (protokol 0.3.7-R1), hanya label string-nya yang diubah
#      (settings.ini version=...). Server (open.mp) membaca nomor itu, jadi 0.3.DL / R5 tidak terdeteksi walau labelnya benar.
#      Opsional (default tidak berubah): settings.ini  NetVersion=4062  -> kirim 4062 (protokol 0.3.7-R5 / 0.3.DL-R1).
p = S + '/net/netgame.cpp'
s = rd(p)
s = patch(s, r'int iVersion = 4057;',
"""int iVersion = 4057;
	{
		// pilihan launcher "0.3.DL-R1" -> protokol DL (4062); 0.3.7 dan 0.3.7-R5 tetap 4057 (semua revisi 0.3.7 memakai 4057).
		// NetVersion=4057/4062 di settings.ini masih bisa menimpa.
		char acroPth[256]; snprintf(acroPth, sizeof acroPth, "%sSAMP/settings.ini", g_pszStorage);
		if (pSettings && strstr(pSettings->Get().szVersion, "DL")) iVersion = 4062;
		if (FILE* acroF = fopen(acroPth, "r")) { char ln[160]; int v; while (fgets(ln, sizeof ln, acroF)) if (sscanf(ln, " NetVersion = %d", &v) == 1 && (v == 4057 || v == 4062)) iVersion = v; fclose(acroF); }
		FLog("NETVERSION: protokol %d, label '%s'", iVersion, pSettings ? pSettings->Get().szVersion : SAMP_VERSION);
	}""", 'net version opsional')
wr(p, s)
print('OK  v4.9: simbol libsamp diekspor (nama fungsi di log sampler), NetVersion opsional')

# ============================================================ BAGIAN 36 (v4.11)
# Diagnosa voice: di log v4.6-v4.10 tidak pernah muncul "serverInfo" maupun "keepalive UDP" -> client mengirim ConnectPacket
# di ClientJoin, tetapi balasan sampvoice (paket id 222) tidak pernah diproses. Catat tiap paket 222 yang masuk (tipe+panjang)
# dan alasan serverInfo ditolak, supaya jelas: server tidak membalas, atau balasannya ditolak client.
p = S + '/net/netgame.cpp'
s = rd(p)
s = patch(s, r'case Network::kRaknetPacketId: \{\n\s*Network::OnRaknetReceive\(pkt\);',
"""case Network::kRaknetPacketId: {
                { static int s_acroV = 0; if (s_acroV++ < 20) FLog("[sv] paket 222 masuk, panjang=%u", (unsigned)pkt->length); }
                Network::OnRaknetReceive(pkt);""", 'voice diag 222')
wr(p, s)
p = S + '/voice_new/Network.cpp'
s = rd(p)
s = patch(s, r'(bs\.Read\(controlPacketPtr->length\);\n)',
"""bs.Read(controlPacketPtr->length);
    { static int s_acroC = 0; if (s_acroC++ < 30) FLog("[sv] kontrol paket tipe=%d panjang=%d", (int)controlPacketPtr->packet, (int)controlPacketPtr->length); }
""", 'voice diag ctrl')
s = patch(s, r'(const auto& stData = \*reinterpret_cast<SV::ServerInfoPacket\*>\(controlPacketPtr->data\);\n\s*)if\(controlPacketPtr->length != sizeof\(stData\)\) return false;',
"""const auto& stData = *reinterpret_cast<SV::ServerInfoPacket*>(controlPacketPtr->data);
            if(controlPacketPtr->length != sizeof(stData)) { FLog("[sv:err] serverInfo ditolak: panjang %d, seharusnya %d", (int)controlPacketPtr->length, (int)sizeof(stData)); return false; }""", 'voice diag serverinfo len')
wr(p, s)
print('OK  v4.11: diagnosa paket voice (222 / serverInfo)')

# ============================================================ BAGIAN 37 (v4.12)
# (a) FPS: log v4.11 -> CEntity_Render_hook 36-52% + CObjectPool::FindObjectFromGtaPtr 5-20% dari waktu render thread
#     saat frame drop. Penyebab: tiap entity yang dirender memanggil GetObjectFromGtaPtr (scan linear 1000 slot) lalu
#     loop semua RemoveBuilding + akar kuadrat jarak. Perbaikan: cek model dulu (murah), lookup objek pakai hash map.
# (b) Voice: Timer::Tick() tidak pernah dipanggil -> Timer::Get() selalu 0 -> keepalive UDP tidak pernah dikirim
#     -> server tidak membalas pluginInit -> tidak pernah Connected. Timer::Get() sekarang membaca jam langsung.
p = S + '/voice_new/include/util/Timer.cpp'
s = rd(p)
s = patch(s, r'Timer::time_t Timer::Get\(\) noexcept\s*\{.*?\n\}',
r'''Timer::time_t Timer::Get() noexcept
{
    return std::chrono::duration_cast<std::chrono::milliseconds>
           (std::chrono::steady_clock::now().time_since_epoch()).count();
}''', 'voice Timer::Get jam langsung')
wr(p, s)

p = S + '/net/objectpool.h'
s = rd(p)
s = patch(s, r'#pragma once\n', '#pragma once\n#include <unordered_map>\n', 'objectpool include map')
s = patch(s, r'CObject \*GetObjectFromGtaPtr\(CEntityGTA \*pGtaObject\)\s*\{.*?return 0;\s*\}',
r'''CObject *GetObjectFromGtaPtr(CEntityGTA *pGtaObject)
    {
        return LookupGtaPtr((const void*)pGtaObject);
    }

    CObject* LookupGtaPtr(const void* p);
    void MarkMapDirty() { m_bMapDirty = true; }''', 'objectpool GetObjectFromGtaPtr O(1)')
s = patch(s, r'private:\n\tint\s+m_iObjectCount;',
r'''private:
	std::unordered_map<const void*, CObject*> m_GtaMap;
	bool		m_bMapDirty = true;
	int			m_iObjectCount;''', 'objectpool map member')
wr(p, s)

p = S + '/net/objectpool.cpp'
s = rd(p)
s = patch(s, r'bool CObjectPool::New\(OBJECTID ObjectID, int iModel, CVector vecPos, CVector vecRot, float fDrawDistance\)\n\{',
r'''bool CObjectPool::New(OBJECTID ObjectID, int iModel, CVector vecPos, CVector vecRot, float fDrawDistance)
{
	m_bMapDirty = true;''', 'objectpool New dirty')
s = patch(s, r'bool CObjectPool::Delete\(OBJECTID ObjectID\)\n\{',
r'''bool CObjectPool::Delete(OBJECTID ObjectID)
{
	m_bMapDirty = true;''', 'objectpool Delete dirty')
s = patch(s, r'(\tm_bObjectSlotState\[ObjectID\] = true;\n)(\treturn true;)',
r'''\1\tm_bMapDirty = true;
\2''', 'objectpool New dirty 2') if False else s
s = patch(s, r'CObject\* CObjectPool::FindObjectFromGtaPtr\(CPhysical\* pGtaObject\)\n\{.*?\n\}\n',
r'''CObject* CObjectPool::LookupGtaPtr(const void* p)
{
	if (!p) return nullptr;
	if (m_bMapDirty)
	{
		m_GtaMap.clear();
		for (OBJECTID i = 0; i < MAX_OBJECTS; i++)
			if (m_pObjects[i] && m_pObjects[i]->m_pEntity)
				m_GtaMap[(const void*)m_pObjects[i]->m_pEntity] = m_pObjects[i];
		m_bMapDirty = false;
	}
	auto it = m_GtaMap.find(p);
	return it == m_GtaMap.end() ? nullptr : it->second;
}

CObject* CObjectPool::FindObjectFromGtaPtr(CPhysical* pGtaObject)
{
	return LookupGtaPtr((const void*)pGtaObject);
}
''', 'objectpool Find O(1)')
# New(): m_pEntity terisi di konstruktor, jadi tandai dirty lagi setelah objek dibuat
s = patch(s, r'(if \(!m_pObjects\[ObjectID\]\) return false;\n)', r'''if (!m_pObjects[ObjectID]) return false;
	m_bMapDirty = true;
''', 'objectpool New dirty setelah buat')
wr(p, s)

p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'if\(iBuildingToRemoveCount > 1\)\n\s*\{\n\s*if\(pEntity && \*\(uintptr_t\*\)pEntity != g_libGTASA\+\(VER_x32 \? 0x667D18:0x8300A0\) && !pNetGame->GetObjectPool\(\)->GetObjectFromGtaPtr\(pEntity\)\)\n\s*\{\n\s*for \(auto &entry : RemoveBuildingData\)\n\s*\{.*?return;\n\s*\}\n\s*\}\n\s*\}\n\s*\}\n\s*\}\n',
r'''if(iBuildingToRemoveCount > 1 && pEntity && *(uintptr_t*)pEntity != g_libGTASA+(VER_x32 ? 0x667D18:0x8300A0))
    {
        const unsigned short acroModel = (unsigned short)pEntity->GetModelId();
        for (auto &entry : RemoveBuildingData)
        {
            if (entry.usModelIndex != acroModel) continue;
            const float dx = entry.vecPos.x - pEntity->GetMatrix().m_pos.x;
            const float dy = entry.vecPos.y - pEntity->GetMatrix().m_pos.y;
            const float dz = entry.vecPos.z - pEntity->GetMatrix().m_pos.z;
            if (dx*dx + dy*dy + dz*dz <= entry.fRange * entry.fRange)
            {
                if (pNetGame && !pNetGame->GetObjectPool()->GetObjectFromGtaPtr(pEntity))
                {
                    pEntity->m_bUsesCollision = 0;
                    pEntity->m_bCollisionProcessed = 0;
                    return;
                }
            }
        }
    }
''', 'CEntity_Render_hook cepat')
wr(p, s)
print('OK  v4.12: voice Timer diperbaiki, lookup objek O(1), CEntity_Render_hook cek model dulu')

# ============================================================ BAGIAN 38 (v4.13)
# (a) Sampler: catat rantai pemanggil (frame-pointer arm64 / LR arm32) dan laporkan SIAPA yang memanggil fungsi libc yang menunggu
#     (syscall/read/nanosleep ~28% di /ds2) -> tahu apakah menunggu GPU (eglSwapBuffers/driver), mutex streaming, atau limiter.
# (b) Watchdog: kalau thread render tidak menggambar frame >=3 dtk, tulis "FREEZE:" + sampel di mana macetnya (untuk freeze Central).
# (c) Spawn(): log tiap langkah supaya ketahuan langkah mana yang macet.
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'static volatile int g_acroSampN = 0;\n',
r'''static volatile int g_acroSampN = 0;
static volatile uintptr_t g_acroCall[4096][5];
static volatile uint32_t g_acroFrames = 0;
''', 'sampler array pemanggil')
s = patch(s, r'    int n = g_acroSampN;\n    if \(n < 4096\) \{ g_acroSamp\[n\] = pc; g_acroSampN = n \+ 1; \}\n\}',
r'''    int n = g_acroSampN;
    if (n < 4096)
    {
        uintptr_t c[5] = { 0, 0, 0, 0, 0 };
#if defined(__aarch64__)
        uintptr_t fp = (uintptr_t)uc->uc_mcontext.regs[29], sp = (uintptr_t)uc->uc_mcontext.sp;
        c[0] = (uintptr_t)uc->uc_mcontext.regs[30];
        for (int k = 1; k < 5; k++)
        {
            if ((fp & 15) || fp < sp || fp > sp + (8u << 20)) break;
            uintptr_t nx = ((uintptr_t*)fp)[0], ret = ((uintptr_t*)fp)[1];
            c[k] = ret;
            if (nx <= fp) break;
            fp = nx;
        }
#else
        c[0] = (uintptr_t)uc->uc_mcontext.arm_lr;
#endif
        for (int k = 0; k < 5; k++) g_acroCall[n][k] = c[k];
        g_acroSamp[n] = pc; g_acroSampN = n + 1;
    }
}''', 'handler rantai pemanggil')
s = patch(s, r'static void acroSampStart\(\)\n\{', 'static void acroSampReport();\nstatic void acroSampStart()\n{', 'forward decl report')
s = patch(s, r'    FLog\("SAMPEL: sampler PC thread render aktif \(8 ms\)"\);\n\}',
r'''    std::thread([]() {
        uint32_t last = g_acroFrames; int stall = 0;
        for (;;)
        {
            sleep(1);
            uint32_t c = g_acroFrames;
            if (c == last) { stall++; if (stall == 3 || stall == 8) { FLog("FREEZE: thread render tidak menggambar frame %d dtk (kalau sedang loading = normal)", stall); acroSampReport(); } }
            else stall = 0;
            last = c;
        }
    }).detach();
    FLog("SAMPEL: sampler PC thread render aktif (8 ms) + watchdog freeze");
}''', 'watchdog freeze')
s = patch(s, r'    int n = g_acroSampN; if \(n > 4096\) n = 4096;\n    static uintptr_t snap\[4096\];\n    for \(int i = 0; i < n; i\+\+\) snap\[i\] = g_acroSamp\[i\];',
r'''    int n = g_acroSampN; if (n > 4096) n = 4096;
    static uintptr_t snap[4096];
    static uintptr_t callSnap[4096][5];
    for (int i = 0; i < n; i++) { snap[i] = g_acroSamp[i]; for (int k = 0; k < 5; k++) callSnap[i][k] = g_acroCall[i][k]; }''', 'report snapshot pemanggil')
s = patch(s, r'    top\(funcs, "SAMPEL fungsi", 7\);\n\}',
r'''    top(funcs, "SAMPEL fungsi", 7);
    {
        // untuk sampel yang berhenti di libc (menunggu), cari pemanggil pertama di luar libc
        std::map<std::string, int> callers; int nl = 0;
        for (int i = 0; i < n; i++)
        {
            Dl_info di; memset(&di, 0, sizeof di);
            if (!(dladdr((void*)snap[i], &di) && di.dli_fname && strstr(di.dli_fname, "libc.so"))) continue;
            nl++;
            std::string who = "(tidak terlacak)";
            for (int k = 0; k < 5; k++)
            {
                uintptr_t a = callSnap[i][k]; if (!a) break;
                Dl_info d2; memset(&d2, 0, sizeof d2);
                if (!dladdr((void*)a, &d2) || !d2.dli_fname) continue;
                if (strstr(d2.dli_fname, "libc.so")) continue;
                const char* b = strrchr(d2.dli_fname, '/'); b = b ? b + 1 : d2.dli_fname;
                char tmp[200];
                if (d2.dli_sname) snprintf(tmp, sizeof tmp, "%s!%s", b, d2.dli_sname);
                else snprintf(tmp, sizeof tmp, "%s+0x%lx", b, (unsigned long)(a - (uintptr_t)d2.dli_fbase));
                who = tmp; break;
            }
            callers[who]++;
        }
        if (nl >= 20)
        {
            std::vector<std::pair<int, std::string>> v;
            for (auto& kv : callers) v.push_back({ kv.second, kv.first });
            std::sort(v.begin(), v.end(), [](const std::pair<int, std::string>& a, const std::pair<int, std::string>& b) { return a.first > b.first; });
            char ln[600]; int l = snprintf(ln, sizeof ln, "SAMPEL menunggu-libc=%d%% dipanggil oleh:", nl * 100 / n);
            for (int i = 0; i < (int)v.size() && i < 5; i++) l += snprintf(ln + l, sizeof ln - l, " %s=%d%%", v[i].second.c_str(), v[i].first * 100 / n);
            FLog("%s", ln);
        }
    }
}''', 'report pemanggil libc')
s = patch(s, r'(    if \(!s_acroSampOn\) \{ s_acroSampOn = true; acroSampStart\(\); \}\n)',
r'''    if (!s_acroSampOn) { s_acroSampOn = true; acroSampStart(); }
    g_acroFrames++;
''', 'hitung frame')
wr(p, s)

p = S + '/net/localplayer.cpp'
s = rd(p)
s = patch(s, r'(\tCCamera::SetBehindPlayer\(\);\n\tpGame->DisplayHUD\(true\);)', r'''\tFLog("SPAWN: mulai (skin=%d)", (int)m_SpawnInfo.iSkin);
	CCamera::SetBehindPlayer();
	pGame->DisplayHUD(true);''', 'spawn log 1') if False else s
s = patch(s, r'(\tpGame->RefreshStreamingAt\(m_SpawnInfo\.vecPos\.x, m_SpawnInfo\.vecPos\.y\);\n)',
r'''	FLog("SPAWN: mulai, skin=%d pos=%.0f,%.0f,%.0f", (int)m_SpawnInfo.iSkin, m_SpawnInfo.vecPos.x, m_SpawnInfo.vecPos.y, m_SpawnInfo.vecPos.z);
	pGame->RefreshStreamingAt(m_SpawnInfo.vecPos.x, m_SpawnInfo.vecPos.y);
	FLog("SPAWN: streaming di-refresh");
''', 'spawn log refresh')
s = patch(s, r'(\tm_pPlayerPed->RestartIfWastedAt\(&m_SpawnInfo\.vecPos, m_SpawnInfo\.fRotation\);\n)\tm_pPlayerPed->SetModelIndex\(m_SpawnInfo\.iSkin\);\n', r'''	m_pPlayerPed->RestartIfWastedAt(&m_SpawnInfo.vecPos, m_SpawnInfo.fRotation);
	FLog("SPAWN: restart-if-wasted selesai");
	m_pPlayerPed->SetModelIndex(m_SpawnInfo.iSkin);
	FLog("SPAWN: skin terpasang");
''', 'spawn log skin')
s = patch(s, r'(\tm_iDisplayZoneTick = GetTickCount\(\) \+ 1000;\n)', r'''	FLog("SPAWN: selesai, RPC Spawn terkirim");
	m_iDisplayZoneTick = GetTickCount() + 1000;
''', 'spawn log selesai')
wr(p, s)
print('OK  v4.13: sampler pemanggil-libc, watchdog FREEZE, log langkah Spawn')

# ============================================================ BAGIAN 39 (v4.14)
# (a) FREEZE/FORCE CLOSE saat Spawn di server 0.3.DL: log v4.13 -> posisi spawn kebaca geser (x=sampah, y/z = x/y asli),
#     lalu thread render macet di CWorldScan::ScanWorld / CWaterLevel::BlockHit (koordinat ngaco) -> SIGSEGV.
#     Protokol DL menambah 4 byte di SetSpawnInfo setelah skin. Baca sesuai panjang paket + validasi posisi.
# (b) audio stream: BASS_StreamCreateURL gagal kode 10 (FILEOPEN) -> coba ulang tanpa flag STATUS/BLOCK, lalu http://, + UA browser.
# (c) /dl: tampilkan info kendaraan seperti client PC (id, model, subtype, health, jarak, posisi).
# (d) voice: sudah Connected (pluginInit masuk) tapi tidak ada suara/ikon -> hitung paket UDP masuk / stream tak dikenal.
p = S + '/net/scriptrpc.cpp'
s = rd(p)
s = patch(s, r'\tPLAYER_SPAWN_INFO spawnInfo;\n\tRakNet::BitStream bsData\(Data, \(iBitLength / 8\) \+ 1, false\);\n\tbsData\.Read\(\(char\*\)&spawnInfo, sizeof\(PLAYER_SPAWN_INFO\)\);\n',
r'''	PLAYER_SPAWN_INFO spawnInfo;
	memset(&spawnInfo, 0, sizeof spawnInfo);
	RakNet::BitStream bsData(Data, (iBitLength / 8) + 1, false);
	{
		const int acroBytes = (iBitLength + 7) / 8;
		if (acroBytes >= (int)sizeof(PLAYER_SPAWN_INFO) + 4)
		{
			// protokol 0.3.DL: ada 4 byte tambahan setelah skin
			bsData.Read((char*)&spawnInfo, 5);
			uint32_t acroExtra = 0; bsData.Read(acroExtra);
			bsData.Read(((char*)&spawnInfo) + 5, sizeof(PLAYER_SPAWN_INFO) - 5);
		}
		else bsData.Read((char*)&spawnInfo, sizeof(PLAYER_SPAWN_INFO));
		FLog("SETSPAWNINFO: panjang=%d byte (0.3.7=%d), skin=%d pos=%.1f,%.1f,%.1f", acroBytes, (int)sizeof(PLAYER_SPAWN_INFO), (int)spawnInfo.iSkin, spawnInfo.vecPos.x, spawnInfo.vecPos.y, spawnInfo.vecPos.z);
		if (!(fabsf(spawnInfo.vecPos.x) < 20000.0f && fabsf(spawnInfo.vecPos.y) < 20000.0f && fabsf(spawnInfo.vecPos.z) < 5000.0f))
		{
			FLog("SETSPAWNINFO: posisi tidak masuk akal, diganti 0,0,10 supaya tidak macet");
			spawnInfo.vecPos.x = 0.0f; spawnInfo.vecPos.y = 0.0f; spawnInfo.vecPos.z = 10.0f;
		}
	}
''', 'SetSpawnInfo DL 4 byte')
wr(p, s)

p = S + '/audiostream.cpp'
s = rd(p)
s = patch(s, r'\tbassStream = BASS_StreamCreateURL\(g_szAudioStreamUrl, 0, 0x940000, 0,0\);\n',
r'''	bassStream = BASS_StreamCreateURL(g_szAudioStreamUrl, 0, 0x940000, 0,0);
	if (!bassStream)
	{
		FLog("Audio: percobaan 1 gagal kode=%d, coba tanpa flag STATUS/BLOCK", (int)BASS_ErrorGetCode());
		bassStream = BASS_StreamCreateURL(g_szAudioStreamUrl, 0, 0x40000, 0, 0);
	}
	if (!bassStream && strncmp(g_szAudioStreamUrl, "https://", 8) == 0)
	{
		char acroHttp[300]; snprintf(acroHttp, sizeof acroHttp, "http://%s", g_szAudioStreamUrl + 8);
		FLog("Audio: percobaan 2 gagal kode=%d, coba http:// %s", (int)BASS_ErrorGetCode(), acroHttp);
		bassStream = BASS_StreamCreateURL(acroHttp, 0, 0x40000, 0, 0);
	}
''', 'audio fallback')
s = patch(s, r'BASS_SetConfigPtr\(16, "SA-MP/0\.3"\);', 'BASS_SetConfigPtr(16, "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36");', 'audio UA')
wr(p, s)

p = S + '/net/textlabelpool.cpp'
s = rd(p)
s += r'''

// ---- /dl : info kendaraan seperti client PC ----
bool g_bAcroVehInfo = false;
void AcroDrawVehicleInfo(ImGuiRenderer* renderer)
{
	if (!g_bAcroVehInfo || !pNetGame || !renderer) return;
	CVehiclePool* pool = pNetGame->GetVehiclePool();
	if (!pool) return;
	for (int i = 0; i < MAX_VEHICLES; i++)
	{
		CVehicle* v = pool->GetAt((VEHICLEID)i);
		if (!v || !v->m_pVehicle || !v->m_pVehicle->IsAdded()) continue;
		float dist = v->m_pVehicle->GetDistanceFromLocalPlayerPed();
		if (dist > 80.0f) continue;
		CVector pos = v->m_pVehicle->GetMatrix().m_pos;
		CVector out;
		((void (*)(CVector*, CVector*, float*, float*, bool, bool))(g_libGTASA + (VER_x32 ? 0x005C57E8 + 1 : 0x6E9DF8)))(&pos, &out, 0, 0, 0, 0);
		if (out.z < 1.0f) continue;
		char l1[160], l2[64], l3[120];
		snprintf(l1, sizeof l1, "[id: %d, type: %d subtype: %d Health: %.1f preloaded: %d]", i, (int)v->m_pVehicle->m_nModelIndex, v->GetVehicleSubtype(), v->GetHealth(), v->m_bPreloaded ? 1 : 0);
		snprintf(l2, sizeof l2, "Distance: %.2fm", dist);
		snprintf(l3, sizeof l3, "cPos: %.3f,%.3f,%.3f", pos.x, pos.y, pos.z);
		float fs = UISettings::fontSize() / 2.2f;
		ImColor col = ImColor(0x7F, 0xC8, 0xFF, 0xFF);
		ImVec2 p0(out.x - renderer->calculateTextSize(l1, fs).x / 2, out.y);
		renderer->drawText(p0, col, std::string(l1), true, fs);
		ImVec2 p1(out.x - renderer->calculateTextSize(l2, fs).x / 2, out.y + fs * 1.15f);
		renderer->drawText(p1, col, std::string(l2), true, fs);
		ImVec2 p2(out.x - renderer->calculateTextSize(l3, fs).x / 2, out.y + fs * 2.3f);
		renderer->drawText(p2, col, std::string(l3), true, fs);
	}
}
'''
wr(p, s)

p = S + '/gui/gui.cpp'
s = rd(p)
s = patch(s, r'(\tif \(pNetGame && pNetGame->GetTextLabelPool\(\)\) pNetGame->GetTextLabelPool\(\)->Render\(renderer\(\)\);\n)',
r'''	if (pNetGame && pNetGame->GetTextLabelPool()) pNetGame->GetTextLabelPool()->Render(renderer());
	{ extern void AcroDrawVehicleInfo(ImGuiRenderer*); AcroDrawVehicleInfo(renderer()); }
''', 'gui panggil /dl')
wr(p, s)

p = S + '/gui/samp_widgets/chat.cpp'
s = rd(p)
s = patch(s, r'(\t\t\tpNetGame->SendChatCommand\(input\.c_str\(\)\);\n)',
r'''			if (low == "/dl")
			{
				extern bool g_bAcroVehInfo;
				g_bAcroVehInfo = !g_bAcroVehInfo;
				addDebugMessage("{FFFFFF}Info kendaraan (/dl): %s", g_bAcroVehInfo ? "AKTIF" : "MATI");
				return;
			}
			pNetGame->SendChatCommand(input.c_str());
''', 'cmd /dl')
wr(p, s)

p = S + '/voice_new/Network.cpp'
s = rd(p)
s = patch(s, r'        if\(received == SOCKET_ERROR\)\n            break;\n\n        if\(received < static_cast<decltype\(received\)>\(sizeof\(VoicePacket\)\)\)\n            continue;\n\n        if\(!Network::inputVoicePacket->CheckHeader\(\)\) continue;\n        if\(received != Network::inputVoicePacket->GetFullSize\(\)\) continue;',
r'''        static int s_acroRx = 0, s_acroShort = 0, s_acroBadHdr = 0, s_acroBadSize = 0, s_acroQ = 0;
        static Timer::time_t s_acroLast = 0;
        if(received == SOCKET_ERROR)
        {
            FLog("[sv:err] recv UDP error errno=%d, thread voice berhenti", errno);
            break;
        }
        s_acroRx++;
        if(Timer::Get() - s_acroLast >= 5000)
        {
            s_acroLast = Timer::Get();
            FLog("[sv] UDP voice: masuk=%d pendek=%d header-salah=%d ukuran-salah=%d diantrikan=%d", s_acroRx, s_acroShort, s_acroBadHdr, s_acroBadSize, s_acroQ);
        }

        if(received < static_cast<decltype(received)>(sizeof(VoicePacket)))
        { s_acroShort++; continue; }

        if(!Network::inputVoicePacket->CheckHeader()) { s_acroBadHdr++; continue; }
        if(received != Network::inputVoicePacket->GetFullSize()) { s_acroBadSize++; continue; }
        if(Network::inputVoicePacket->packet != SV::VoicePacketType::keepAlive) s_acroQ++;''', 'voice UDP counters')
wr(p, s)

p = S + '/voice_new/Plugin.cpp'
s = rd(p)
s = patch(s, r'        const auto iter = Plugin::streamTable\.find\(voicePacketRef->stream\);\n        if\(iter == Plugin::streamTable\.end\(\)\) continue;',
r'''        const auto iter = Plugin::streamTable.find(voicePacketRef->stream);
        {
            static int s_acroOk = 0, s_acroNo = 0; static int s_acroN = 0;
            if (iter == Plugin::streamTable.end()) s_acroNo++; else s_acroOk++;
            if ((s_acroN++ % 200) == 0) FLog("[sv] paket suara dari queue: ke-stream-dikenal=%d stream-tak-dikenal=%d jumlah-stream=%d", s_acroOk, s_acroNo, (int)Plugin::streamTable.size());
        }
        if(iter == Plugin::streamTable.end()) continue;''', 'voice stream counter')
wr(p, s)
print('OK  v4.14: SetSpawnInfo DL, audio fallback, /dl, diagnosa voice UDP')

# ============================================================ BAGIAN 40 (v4.15)
# (a) VOICE (kemungkinan akar masalah): socket UDP voice BLOCKING tanpa timeout. Keepalive hanya dikirim saat recv() kembali,
#     jadi saat sepi tidak ada keepalive -> server melepas pendengar -> suara PC tidak pernah dikirim ke HP (masuk=48, diantrikan=0).
#     Sekarang recv timeout 100 ms, keepalive tiap 2 dtk dijamin.
# (b) AUDIO STREAM dari server: BASS build ini tanpa HTTPS (kode 10 = BASS_ERROR_SSL). HTTPS diunduh lewat Java (HttpURLConnection)
#     ke cache lalu diputar dari file; fallback http:// tetap ada.
# (c) KAMERA melihat belakang saat tombol mic ditekan: sentuhan yang dimulai di tombol mic tidak lagi diteruskan ke game;
#     CPad::GetLookBehindForPed hook tidak lagi jatuh tanpa return.
p = S + '/voice_new/Network.cpp'
s = rd(p)
s = patch(s, r'    while\(true\)\n    \{\n        if\(curTime - keepAliveLastTime >= kKeepAliveInterval\)',
r'''    {
        struct timeval acroTv; acroTv.tv_sec = 0; acroTv.tv_usec = 100000;
        setsockopt(Network::socketHandle, SOL_SOCKET, SO_RCVTIMEO, (const void*)&acroTv, sizeof acroTv);
    }
    while(true)
    {
        if(curTime - keepAliveLastTime >= kKeepAliveInterval)''', 'voice recv timeout') if False else s
s = patch(s, r'        const auto curTime = Timer::Get\(\);\n',
r'''        const auto curTime = Timer::Get();
        {
            static bool s_acroTo = false;
            if (!s_acroTo && Network::socketHandle != INVALID_SOCKET)
            {
                struct timeval acroTv; acroTv.tv_sec = 0; acroTv.tv_usec = 100000;
                setsockopt(Network::socketHandle, SOL_SOCKET, SO_RCVTIMEO, (const void*)&acroTv, sizeof acroTv);
                s_acroTo = true;
                FLog("[sv] recv timeout 100 ms dipasang (keepalive 2 dtk dijamin)");
            }
        }
''', 'voice recv timeout')
s = patch(s, r'        if\(received == SOCKET_ERROR\)\n        \{\n            FLog\("\[sv:err\] recv UDP error errno=%d, thread voice berhenti", errno\);\n            break;\n        \}\n        s_acroRx\+\+;',
r'''        if(received == SOCKET_ERROR)
        {
            if (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR || errno == ECONNREFUSED) continue;
            FLog("[sv:err] recv UDP error errno=%d, thread voice berhenti", errno);
            break;
        }
        s_acroRx++;''', 'voice recv EAGAIN')
wr(p, s)

p = M + '/java/com/samp/mobile/game/SAMP.java'
s = rd(p)
s = patch(s, r'    public void exitGame\(\)\{',
r'''    // dipanggil dari native (audiostream.cpp): unduh URL HTTPS ke cache karena BASS tanpa SSL. Return path file atau null.
    public String acroFetch(String urlStr) {
        java.net.HttpURLConnection c = null;
        try {
            java.net.URL u = new java.net.URL(urlStr);
            for (int i = 0; i < 6; i++) {
                c = (java.net.HttpURLConnection) u.openConnection();
                c.setConnectTimeout(8000);
                c.setReadTimeout(10000);
                c.setInstanceFollowRedirects(false);
                c.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36");
                int code = c.getResponseCode();
                if (code >= 300 && code < 400) {
                    String loc = c.getHeaderField("Location");
                    c.disconnect();
                    if (loc == null) return null;
                    u = new java.net.URL(u, loc);
                    continue;
                }
                break;
            }
            if (c == null || c.getResponseCode() != 200) return null;
            long len = c.getContentLength();
            if (len > 40L * 1024 * 1024) return null;
            java.io.File f = new java.io.File(getCacheDir(), "acro_stream.mp3");
            long t0 = System.currentTimeMillis();
            long total = 0;
            boolean ok = true;
            try (java.io.InputStream in = c.getInputStream(); java.io.FileOutputStream out = new java.io.FileOutputStream(f)) {
                byte[] buf = new byte[16384];
                int n;
                while ((n = in.read(buf)) > 0) {
                    out.write(buf, 0, n);
                    total += n;
                    if (total > 40L * 1024 * 1024 || System.currentTimeMillis() - t0 > 30000) { ok = false; break; }
                }
            }
            if (!ok || total < 1024) { f.delete(); return null; }
            return f.getAbsolutePath();
        } catch (Throwable t) {
            return null;
        } finally {
            if (c != null) c.disconnect();
        }
    }

    public void exitGame(){''', 'SAMP.java acroFetch')
wr(p, s)

p = S + '/audiostream.cpp'
s = rd(p)
s = patch(s, r'(extern CGame\* pGame;\n)',
r'''extern CGame* pGame;
#include "java/jniutil.h"
extern CJavaWrapper* pJavaWrapper;

// unduh URL HTTPS lewat Java (BASS build ini tidak punya SSL)
static bool acroJavaFetch(const char* url, char* outPath, size_t n)
{
	if (!javaVM || !pJavaWrapper || !pJavaWrapper->activity) return false;
	JNIEnv* env = nullptr; bool attached = false;
	if (javaVM->GetEnv((void**)&env, JNI_VERSION_1_6) != JNI_OK)
	{
		if (javaVM->AttachCurrentThread(&env, nullptr) != JNI_OK) return false;
		attached = true;
	}
	bool ok = false;
	jclass cls = env->GetObjectClass(pJavaWrapper->activity);
	jmethodID mid = cls ? env->GetMethodID(cls, "acroFetch", "(Ljava/lang/String;)Ljava/lang/String;") : nullptr;
	if (mid)
	{
		jstring js = env->NewStringUTF(url);
		jstring r = (jstring)env->CallObjectMethod(pJavaWrapper->activity, mid, js);
		if (env->ExceptionCheck()) { env->ExceptionClear(); r = nullptr; }
		if (r)
		{
			const char* c = env->GetStringUTFChars(r, 0);
			snprintf(outPath, n, "%s", c);
			env->ReleaseStringUTFChars(r, c);
			env->DeleteLocalRef(r);
			ok = true;
		}
		env->DeleteLocalRef(js);
	}
	else if (env->ExceptionCheck()) env->ExceptionClear();
	if (cls) env->DeleteLocalRef(cls);
	if (attached) javaVM->DetachCurrentThread();
	return ok;
}
''', 'audio java fetch fungsi')
s = patch(s, r'\tif \(!bassStream && strncmp\(g_szAudioStreamUrl, "https://", 8\) == 0\)\n\t\{\n\t\tchar acroHttp',
r'''	if (!bassStream && strncmp(g_szAudioStreamUrl, "https://", 8) == 0)
	{
		char acroFile[400]; acroFile[0] = 0;
		FLog("Audio: BASS tanpa HTTPS, unduh lewat Java: %s", g_szAudioStreamUrl);
		if (acroJavaFetch(g_szAudioStreamUrl, acroFile, sizeof acroFile) && acroFile[0])
		{
			FLog("Audio: terunduh ke %s, putar dari file", acroFile);
			bassStream = BASS_StreamCreateFile(0, acroFile, 0, 0, 0x40000);
			if (!bassStream) FLog("Audio: StreamCreateFile gagal, kode=%d", (int)BASS_ErrorGetCode());
		}
		else FLog("Audio: unduh Java gagal (stream langsung/terlalu besar/tidak terjangkau)");
	}
	if (!bassStream && strncmp(g_szAudioStreamUrl, "https://", 8) == 0)
	{
		char acroHttp''', 'audio urutan java lalu http')
wr(p, s)

p = S + '/game/pad.cpp'
s = rd(p)
s = patch(s, r'\tif \(vbutton->countdown > 50\) return 0;\n\n\t//return 0;\n\}',
r'''	if (vbutton && vbutton->countdown > 50) return 0;

	return result;
}''', 'GetLookBehindForPed return')
wr(p, s)

p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'(\t\t// fix: selama BELUM spawn dan masih ada textdraw server)',
r'''		// fix: sentuhan yang dimulai di tombol mic tidak diteruskan ke game (kamera tidak ikut melihat belakang)
		{
			static bool s_acroMicTouch[16];
			VoiceButton* acroVb = pUI->voicebutton();
			if (acroVb && num >= 0 && num < 16 && pSettings && pSettings->Get().bVoiceChatEnable)
			{
				if (type == 2)
				{
					const ImVec2 a = acroVb->absolutePosition(), sz = acroVb->size();
					const float pad = 12.0f;
					if (posX >= a.x - pad && posX <= a.x + sz.x + pad && posY >= a.y - pad && posY <= a.y + sz.y + pad)
						s_acroMicTouch[num] = true;
				}
				if (s_acroMicTouch[num])
				{
					if (type == 1) s_acroMicTouch[num] = false;
					return AND_TouchEvent(1, num, 0, 0);
				}
			}
		}

		// fix: selama BELUM spawn dan masih ada textdraw server''', 'sentuhan mic tidak ke game')
wr(p, s)
print('OK  v4.15: voice recv timeout, audio HTTPS via Java, tombol mic tidak memutar kamera')

# ============================================================ BAGIAN 41 (v4.16)
# VOICE KELUAR (HP bicara -> PC tidak dengar): Network::SendVoicePacket mengirim alamat OBJEK container (&outputVoicePacket =
# header vector), bukan isi paket -> server menerima sampah. Dipakai GetData() (byte paket sebenarnya).
# + semua LogVoice juga masuk samp_log (batas 400 baris) dan hitung paket suara terkirim.
p = S + '/voice_new/Network.cpp'
s = rd(p)
s = patch(s, r'    const auto voicePacketAddr = reinterpret_cast<const char\*>\(&Network::outputVoicePacket\);',
r'''    const auto voicePacketAddr = reinterpret_cast<const char*>(Network::outputVoicePacket.GetData());''', 'voice kirim isi paket')
s = patch(s, r'    const auto sended = send\(Network::socketHandle, voicePacketAddr, voicePacketSize, NULL\);\n',
r'''    const auto sended = send(Network::socketHandle, voicePacketAddr, voicePacketSize, NULL);
    {
        static int s_acroTx = 0, s_acroTxBad = 0;
        if (sended == voicePacketSize) s_acroTx++; else s_acroTxBad++;
        if (((s_acroTx + s_acroTxBad) % 50) == 1)
            FLog("[sv] MIC: paket suara terkirim=%d gagal=%d (ukuran %d, hasil %d, errno %d)", s_acroTx, s_acroTxBad, voicePacketSize, (int)sended, sended < 0 ? errno : 0);
    }
''', 'voice hitung kirim')
wr(p, s)

p = S + '/main.cpp'
s = rd(p)
s = patch(s, r'(\tmemset\(buffer, 0, sizeof\(buffer\)\);\n\n\tva_list arg;\n\tva_start\(arg, fmt\);\n\tvsnprintf\(buffer, sizeof\(buffer\), fmt, arg\);\n\tva_end\(arg\);\n\n\t__android_log_write\(ANDROID_LOG_INFO, "AXL", buffer\);\n)',
r'''	memset(buffer, 0, sizeof(buffer));

	va_list arg;
	va_start(arg, fmt);
	vsnprintf(buffer, sizeof(buffer), fmt, arg);
	va_end(arg);

	__android_log_write(ANDROID_LOG_INFO, "AXL", buffer);
	{
		static int s_acroLv = 0;
		if (s_acroLv < 400) { s_acroLv++; FLog("%s", buffer); }
	}
''', 'LogVoice ke samp_log')
wr(p, s)

p = S + '/voice_new/Plugin.cpp'
s = rd(p)
s = patch(s, r'(                if \(vbutton->recording\(\) && Plugin::recordStatus == 0\)\n                \{\n)',
r'''                if (vbutton->recording() && Plugin::recordStatus == 0)
                {
                    static int s_acroMic = 0;
                    if (s_acroMic++ < 30) FLog("[sv] MIC: tombol ditekan; microEnable=%d recordBusy=%d record-siap=%d", (int)PluginConfig::GetMicroEnable(), (int)Plugin::recordBusy, (int)Record::IsInited());
''', 'mic log tekan') if False else s
wr(p, s)
print('OK  v4.16: voice kirim isi paket (bukan alamat container), log MIC')

# ============================================================ BAGIAN 42 (v4.17)
# (a) MIC: log v4.16 -> "[sv:err:record:init] failed to create record stream (code:49)" = BASS_ERROR_DENIED: izin RECORD_AUDIO
#     belum diberikan saat plugin init -> rekaman tidak pernah hidup (terkirim=0). Sekarang minta izin dari game (dialog Android)
#     dan init rekaman diulang saat tombol mic ditekan.
# (b) AUDIO: CAudioStream::Play -> Stop(true) menunggu thread lama sampai timeout jaringan BASS (10 dtk x beberapa percobaan)
#     => game freeze lama saat server mengirim PlayAudioStream berturut-turut. Tunggu maksimal 300 ms, sisanya dijadwalkan
#     (Process) dan percobaan fallback dihentikan kalau sudah diminta stop.
p = M + '/java/com/samp/mobile/game/SAMP.java'
s = rd(p)
s = patch(s, r'    public void exitGame\(\)\{',
r'''    // minta izin mikrofon dari native saat BASS_RecordStart ditolak (kode 49 = DENIED)
    public void acroAskMic() {
        try {
            if (android.os.Build.VERSION.SDK_INT >= 23 && checkSelfPermission("android.permission.RECORD_AUDIO") != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                runOnUiThread(new Runnable() {
                    public void run() {
                        try { requestPermissions(new String[]{"android.permission.RECORD_AUDIO"}, 7421); } catch (Throwable t) { }
                    }
                });
            }
        } catch (Throwable t) { }
    }

    public void exitGame(){''', 'SAMP.java acroAskMic')
wr(p, s)

p = S + '/audiostream.cpp'
s = rd(p)
s = patch(s, r'HSTREAM bassStream = 0;\n',
r'''void AcroAskMicPermission()
{
	if (!javaVM || !pJavaWrapper || !pJavaWrapper->activity) return;
	JNIEnv* env = nullptr; bool attached = false;
	if (javaVM->GetEnv((void**)&env, JNI_VERSION_1_6) != JNI_OK)
	{
		if (javaVM->AttachCurrentThread(&env, nullptr) != JNI_OK) return;
		attached = true;
	}
	jclass cls = env->GetObjectClass(pJavaWrapper->activity);
	jmethodID mid = cls ? env->GetMethodID(cls, "acroAskMic", "()V") : nullptr;
	if (mid) { env->CallVoidMethod(pJavaWrapper->activity, mid); }
	if (env->ExceptionCheck()) env->ExceptionClear();
	if (cls) env->DeleteLocalRef(cls);
	if (attached) javaVM->DetachCurrentThread();
}

static char g_acroPendUrl[257];
static float g_acroPendX, g_acroPendY, g_acroPendZ, g_acroPendR;
static bool g_acroPendPos, g_acroPend;
HSTREAM bassStream = 0;
''', 'audio pending decl + AskMic')
s = patch(s, r'\tif \(!bassStream\)\n\t\{\n\t\tFLog\("Audio: percobaan 1 gagal', '\tif (!bassStream && !g_bAudioStreamStop)\n\t{\n\t\tFLog("Audio: percobaan 1 gagal', 'audio stop cek 1')
s = patch(s, r'if \(!bassStream && strncmp\(g_szAudioStreamUrl, "https://", 8\) == 0\)', 'if (!bassStream && !g_bAudioStreamStop && strncmp(g_szAudioStreamUrl, "https://", 8) == 0)', 'audio stop cek 2', count=2)
s = patch(s, r'void CAudioStream::Process\(\)\n\{\n',
r'''void CAudioStream::Process()
{
	if (g_acroPend && !g_bAudioStreamThreadWorked)
	{
		g_acroPend = false;
		Play(g_acroPendUrl, g_acroPendX, g_acroPendY, g_acroPendZ, g_acroPendR, g_acroPendPos);
	}
''', 'audio process pending')
s = patch(s, r'\tif \(!m_bInited\) return false;\n\tStop\(true\);\n',
r'''	if (!m_bInited) return false;
	g_bAudioStreamStop = true;
	for (int w = 0; w < 1500 && g_bAudioStreamThreadWorked; w++) usleep(200); // maks 300 ms, jangan bekukan game
	if (g_bAudioStreamThreadWorked)
	{
		strncpy(g_acroPendUrl, szUrl, 256); g_acroPendUrl[256] = 0;
		g_acroPendX = fX; g_acroPendY = fY; g_acroPendZ = fZ; g_acroPendR = fRadius; g_acroPendPos = bUsePos;
		g_acroPend = true;
		FLog("Audio: thread lama masih menunggu jaringan, permintaan baru dijadwalkan (game tidak dibekukan)");
		return true;
	}
''', 'audio Play tidak membekukan')
s = patch(s, r'\t\twhile \(g_bAudioStreamThreadWorked\)\n\t\t\tusleep\(200\);', '\t\tfor (int w = 0; w < 1500 && g_bAudioStreamThreadWorked; w++) usleep(200);', 'audio Stop bounded')
wr(p, s)

p = S + '/voice_new/Plugin.cpp'
s = rd(p)
s = '#include <cstdint>\nuint32_t g_acroSvBitrate = 24000; bool g_acroRecFail = false;\nextern void AcroAskMicPermission();\n' + s
s = patch(s, r'    if\(!Record::Init\(initPacket\.bitrate\)\)\n    \{\n        LogVoice\("\[sv:inf:plugin:packet:init\] : failed init record"\);\n    \}',
r'''    g_acroSvBitrate = initPacket.bitrate;
    if(!Record::Init(initPacket.bitrate))
    {
        LogVoice("[sv:inf:plugin:packet:init] : failed init record");
        g_acroRecFail = true;
        FLog("[sv] MIC: rekaman gagal init (kode 49 = izin mikrofon ditolak) -> minta izin");
        AcroAskMicPermission();
    }''', 'plugin init gagal minta izin')
s = patch(s, r'(                if \(vbutton->recording\(\) && Plugin::recordStatus == 0\)\n                \{\n)',
r'''                if (vbutton->recording() && Plugin::recordStatus == 0)
                {
                    if (g_acroRecFail)
                    {
                        static unsigned s_acroLastTry = 0;
                        const unsigned acroNow = (unsigned)Timer::Get();
                        if (acroNow - s_acroLastTry > 1500)
                        {
                            s_acroLastTry = acroNow;
                            AcroAskMicPermission();
                            if (Record::Init(g_acroSvBitrate)) { g_acroRecFail = false; FLog("[sv] MIC: init ulang rekaman BERHASIL"); }
                            else FLog("[sv] MIC: init ulang rekaman masih gagal, kode=%d", (int)BASS_ErrorGetCode());
                        }
                    }
''', 'mic retry init saat tekan')
wr(p, s)
print('OK  v4.17: izin mikrofon + init ulang, audio tidak membekukan game')


# ============================================================
# BAGIAN 43 (v4.18): izin mikrofon/penyimpanan saat awal + penjaga model object (crash taman Central)
# ============================================================
p = S + '/game/Models/ModelInfo.h'
s = rd(p)
s = patch(s, r'static CBaseModelInfo\* GetModelInfo\(int index\) \{ return ms_modelInfoPtrs\[index\]; \}',
          'static CBaseModelInfo* GetModelInfo(int index) { return ((unsigned)index < (unsigned)NUM_MODEL_INFOS) ? ms_modelInfoPtrs[index] : nullptr; }',
          'GetModelInfo batas indeks')
wr(p, s)

p = S + '/game/object.cpp'
s = rd(p)
s = patch(s, r'    if\(!CModelInfo::GetModelInfo\(iModel\)\)\n        iModel = 18631; // \?\?\?\?\?\?\?\?',
r'''    if(!CModelInfo::GetModelInfo(iModel))
    {
        static int s_acroBadObj = 0;
        if (s_acroBadObj < 40) { s_acroBadObj++; FLog("OBJEK: model %d tidak ada/di luar batas -> diganti 18631", iModel); }
        iModel = 18631;
    }''', 'object model tidak valid log')
wr(p, s)

p = M + '/java/com/samp/mobile/launcher/SplashActivity.java'
s = rd(p)
s = patch(s, r'                    if \(isPermissionsGranted\(\)\) \{\n\s*mIsBind = bindService\(new Intent\(SplashActivity\.this, UpdateService\.class\), mConnection, Context\.BIND_AUTO_CREATE\);\n\s*\} else \{\n\s*ActivityCompat\.requestPermissions\(SplashActivity\.this,\n\s*permissions,\n\s*1\);\n\s*\}',
r'''                    runOnUiThread(new Runnable() { public void run() { acroStartFlow(); } });''', 'splash alur izin')
new_methods = r'''
    private boolean acroFlowStarted = false;

    private java.util.List<String> acroMissing() {
        java.util.ArrayList<String> l = new java.util.ArrayList<String>();
        if (ContextCompat.checkSelfPermission(this, "android.permission.RECORD_AUDIO") != PackageManager.PERMISSION_GRANTED)
            l.add("android.permission.RECORD_AUDIO");
        if (android.os.Build.VERSION.SDK_INT <= 29) {
            String[] st = {"android.permission.READ_EXTERNAL_STORAGE", "android.permission.WRITE_EXTERNAL_STORAGE"};
            for (String x : st)
                if (ContextCompat.checkSelfPermission(this, x) != PackageManager.PERMISSION_GRANTED) l.add(x);
        }
        return l;
    }

    private void acroBind() {
        if (!mIsBind)
            mIsBind = bindService(new Intent(this, UpdateService.class), mConnection, Context.BIND_AUTO_CREATE);
    }

    private void acroStartFlow() {
        if (acroFlowStarted) return;
        acroFlowStarted = true;
        final java.util.List<String> miss = acroMissing();
        if (miss.isEmpty()) { acroBind(); return; }
        String msg = "Game ini memerlukan izin Mikrofon agar kamu bisa bicara di voice chat";
        if (android.os.Build.VERSION.SDK_INT <= 29) msg += " dan izin Penyimpanan untuk file game";
        msg += ".\n\nIzin cukup diberikan satu kali, setelah itu tidak akan ditanya lagi.";
        new android.app.AlertDialog.Builder(this)
                .setTitle("Izin diperlukan")
                .setMessage(msg)
                .setCancelable(false)
                .setPositiveButton("Lanjut", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int w) {
                        ActivityCompat.requestPermissions(SplashActivity.this, miss.toArray(new String[0]), 1);
                    }
                })
                .setNegativeButton("Nanti", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int w) { acroBind(); }
                })
                .show();
    }

    private void acroSettingsDialog() {
        new android.app.AlertDialog.Builder(this)
                .setTitle("Izin mikrofon ditolak")
                .setMessage("Tanpa izin Mikrofon, suaramu tidak akan terdengar di voice chat.\n\nBuka Pengaturan > Izin > Mikrofon lalu pilih Izinkan.")
                .setCancelable(false)
                .setPositiveButton("Buka Pengaturan", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int w) {
                        try {
                            Intent it = new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
                            it.setData(android.net.Uri.fromParts("package", getPackageName(), null));
                            startActivity(it);
                        } catch (Exception e) { }
                        acroBind();
                    }
                })
                .setNegativeButton("Lanjut tanpa suara", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int w) { acroBind(); }
                })
                .show();
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, @NonNull String[] perms, @NonNull int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, perms, grantResults);
        if (requestCode != 1) return;
        boolean micOk = ContextCompat.checkSelfPermission(this, "android.permission.RECORD_AUDIO") == PackageManager.PERMISSION_GRANTED;
        if (!micOk && !ActivityCompat.shouldShowRequestPermissionRationale(this, "android.permission.RECORD_AUDIO"))
            acroSettingsDialog();
        else
            acroBind();
    }
'''
s = patch(s, r'    @Override\n    public void onRequestPermissionsResult\(.*?\n    \}\n\n(?=    @Override\n    public void onDestroy)',
          new_methods.lstrip('\n') + '\n', 'splash hasil izin')
wr(p, s)
print('OK  v4.18: alur izin awal + penjaga model object')


# ============================================================
# BAGIAN 44 (v4.19): log diagnosis tombol mic (pintu mana yang menahan) + log frame patah (>250 ms)
# ============================================================
p = S + '/voice_new/Plugin.cpp'
s = rd(p)
s = patch(s, r'    int defaultKey = 0x42;\n',
r'''    int defaultKey = 0x42;
    {
        static int s_acroLastRec = -9;
        VoiceButton* acroV = pUI ? pUI->voicebutton() : nullptr;
        const int acroCur = acroV ? (acroV->recording() ? 1 : 0) : -2;
        if (acroCur != s_acroLastRec)
        {
            s_acroLastRec = acroCur;
            FLog("[sv] MIC: tombol rec=%d ikonTampil=%d mute=%d micEnable=%d recordStatus=%d recordBusy=%d initGagal=%d",
                 acroCur, (int)MicroIcon::IsShowed(), (int)Plugin::muteStatus, (int)PluginConfig::GetMicroEnable(),
                 (int)Plugin::recordStatus, (int)Plugin::recordBusy, (int)g_acroRecFail);
        }
    }
''', 'plugin log tombol mic')
s = patch(s, r'(                        if \(!Plugin::recordBusy\)\n                        \{\n                            Plugin::recordStatus = true;\n                            Record::StartRecording\(\);\n)',
r'''                        if (!Plugin::recordBusy)
                        {
                            Plugin::recordStatus = true;
                            Record::StartRecording();
                            FLog("[sv] MIC: StartRecording dipanggil");
''', 'plugin log start rekam')
wr(p, s)

p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'\t\t\t\t\t\ts_acroMicTouch\[num\] = true;',
r'''						{ s_acroMicTouch[num] = true; FLog("[sv] MIC: sentuhan di tombol mic num=%d rec=%d", num, (int)acroVb->recording()); }''', 'hooks log sentuh mic')
s = patch(s, r'sN\+\+;\n        double win',
r'''sN++;
        {
            static auto sLastF = acroT2;
            const double dtF = std::chrono::duration<double, std::milli>(acroT2 - sLastF).count();
            sLastF = acroT2;
            static int sPatah = 0;
            if (dtF > 250.0 && sPatah < 300) { sPatah++; FLog("PATAH: frame %.0f ms (streaming terpakai %zu MB)", dtF, (size_t)(CStreaming::ms_memoryUsed >> 20)); }
        }
        double win''', 'hooks log frame patah')
wr(p, s)
print('OK  v4.19: log diagnosis mic + frame patah')


# ============================================================
# BAGIAN 45 (v4.20): dump isi RPC tak-terdaftar (cari perintah audio server) + skala resolusi render opsional (render_scale.txt)
# ============================================================
p = S + '/vendor/raknet/RakPeer.cpp'
s = rd(p)
s = patch(s, r'\tif \(rpcIndex==UNDEFINED_RPC_INDEX\)\n\t\{\n\t\t// Unregistered function\n',
r'''	if (rpcIndex==UNDEFINED_RPC_INDEX)
	{
		{
			static int s_acroDump[256];
			const unsigned int idD = (unsigned int)((uintptr_t)uniqueIdentifier & 0xFF);
			if (s_acroDump[idD] < 3)
			{
				s_acroDump[idD]++;
				unsigned char acroBuf[160];
				memset(acroBuf, 0, sizeof(acroBuf));
				const int acroBits = (int)rpcParms.numberOfBitsOfData;
				const int acroMax = ((int)sizeof(acroBuf) - 1) * 8;
				const int acroTake = acroBits < acroMax ? acroBits : acroMax;
				if (acroTake > 0) incomingBitStream.ReadBits(acroBuf, acroTake, false);
				char acroTxt[200];
				int acroN = 0;
				for (int i = 0; i < (acroTake + 7) / 8 && acroN < 190; i++)
					acroTxt[acroN++] = (acroBuf[i] >= 32 && acroBuf[i] < 127) ? (char)acroBuf[i] : '.';
				acroTxt[acroN] = 0;
				extern void FLog(const char* fmt, ...);
				FLog("RPC tak-terdaftar id=%u bit=%d isi='%s'", idD, acroBits, acroTxt);
			}
		}
		// Unregistered function
''', 'rakpeer dump rpc tak terdaftar')
wr(p, s)

p = M + '/java/com/nvidia/devtech/NvEventQueueActivity.java'
s = rd(p)
s = patch(s, r'    private int fixedWidth = 0;\n',
r'''    private int fixedWidth = 0;
    private float acroScale = 1.0f;
''', 'nv field skala')
s = patch(s, r'(                    holder\.setFixedSize\(fixedWidth, fixedHeight\);\n                \}\n)',
r'''                    holder.setFixedSize(fixedWidth, fixedHeight);
                }
                try
                {
                    java.io.File acroF = new java.io.File(getExternalFilesDir(null), "render_scale.txt");
                    if (acroF.exists())
                    {
                        java.io.BufferedReader acroR = new java.io.BufferedReader(new java.io.FileReader(acroF));
                        String acroL = acroR.readLine();
                        acroR.close();
                        float acroSc = Float.parseFloat(acroL.trim());
                        if (acroSc >= 0.4f && acroSc < 0.999f)
                        {
                            int acroW = mSurfaceView.getWidth();
                            int acroH = mSurfaceView.getHeight();
                            if (acroW <= 0 || acroH <= 0)
                            {
                                android.util.DisplayMetrics acroDm = getResources().getDisplayMetrics();
                                acroW = acroDm.widthPixels;
                                acroH = acroDm.heightPixels;
                            }
                            acroScale = acroSc;
                            holder.setFixedSize((int) (acroW * acroSc), (int) (acroH * acroSc));
                            System.out.println("ACRO render_scale = " + acroSc);
                        }
                    }
                }
                catch (Exception acroE)
                {
                    acroScale = 1.0f;
                }
''', 'nv terapkan skala')
s = patch(s, r'\(int\) event\.getX\(i\);', '(int) (event.getX(i) * acroScale);', 'nv sentuh x', count=3)
s = patch(s, r'\(int\) event\.getY\(i\);', '(int) (event.getY(i) * acroScale);', 'nv sentuh y', count=3)
wr(p, s)
print('OK  v4.20: dump RPC tak-terdaftar + render_scale.txt')


# ============================================================
# BAGIAN 46 (v4.21): cache tekstur dari texdb (textdraw & SetMaterial memuat ulang tekstur yang sama tiap kali -> frame patah 300-600 ms)
# ============================================================
p = S + '/util/CUtil.cpp'
s = rd(p)
s = '#include <unordered_map>\n#include <string>\n' + s
s = patch(s, r'RwTexture\* CUtil::LoadTextureFromDB\(const char\* dbname, const char\* texture\)\n\{\n',
r'''RwTexture* CUtil::LoadTextureFromDB(const char* dbname, const char* texture)
{
    // cache: tekstur yang sama (db+nama) tidak dimuat ulang dari file; cache menahan 1 referensi sendiri
    static std::unordered_map<std::string, RwTexture*> s_acroTexCache;
    std::string acroKey;
    if (dbname && texture)
    {
        acroKey = std::string(dbname) + "|" + texture;
        auto acroIt = s_acroTexCache.find(acroKey);
        if (acroIt != s_acroTexCache.end())
        {
            if (acroIt->second) ++acroIt->second->refCount;
            return acroIt->second;
        }
    }
''', 'cutil cache awal')
s = patch(s, r'(    auto tex = CUtil::GetTexture\(texture\);\n    if\(!tex\)\n    \{\n        // \(log dihapus: terlalu berisik\)\n)        return nullptr;\n    \}\n\n    TextureDatabaseRuntime::Unregister\(db_handle\);\n\n    return tex;',
r'''    auto tex = CUtil::GetTexture(texture);
    if(!tex)
    {
        // (log dihapus: terlalu berisik)
        return nullptr;
    }

    TextureDatabaseRuntime::Unregister(db_handle);

    if (!acroKey.empty())
    {
        ++tex->refCount; // referensi milik cache
        s_acroTexCache[acroKey] = tex;
    }
    return tex;''', 'cutil cache akhir')
wr(p, s)

p = S + '/game/textdraw.cpp'
s = rd(p)
s = patch(s, r'   FLog\("%s loaded from %s", szTexture, szSlot\);\n', '', 'textdraw log berisik')
wr(p, s)
print('OK  v4.21: cache tekstur texdb')


# ============================================================
# BAGIAN 47 (v4.22): deteksi URL audio di RPC (terdaftar maupun tidak) dan di paket non-RPC dari server
# ============================================================
p = S + '/vendor/raknet/RakPeer.cpp'
s = rd(p)
s = patch(s, r'\tnode = rpcMap\.GetNodeFromIndex\(rpcIndex\);\n',
r'''	{
		static int s_acroUrl = 0;
		if (s_acroUrl < 40 && rpcParms.numberOfBitsOfData >= 64)
		{
			const int acroOff = incomingBitStream.GetReadOffset();
			unsigned char acroB[320];
			memset(acroB, 0, sizeof(acroB));
			const int acroBits = (int)rpcParms.numberOfBitsOfData;
			const int acroMax = ((int)sizeof(acroB) - 1) * 8;
			const int acroTake = acroBits < acroMax ? acroBits : acroMax;
			incomingBitStream.ReadBits(acroB, acroTake, false);
			incomingBitStream.SetReadOffset(acroOff);
			const int acroNb = (acroTake + 7) / 8;
			for (int i = 0; i + 4 < acroNb; i++)
			{
				if (acroB[i] == 'h' && acroB[i + 1] == 't' && acroB[i + 2] == 't' && acroB[i + 3] == 'p')
				{
					char acroT[220];
					int acroN = 0;
					for (int k = i; k < acroNb && acroN < 200; k++)
						acroT[acroN++] = (acroB[k] >= 32 && acroB[k] < 127) ? (char)acroB[k] : '.';
					acroT[acroN] = 0;
					extern void FLog(const char* fmt, ...);
					FLog("RPC id=%u mengandung URL: %s", (unsigned int)((uintptr_t)uniqueIdentifier & 0xFF), acroT);
					s_acroUrl++;
					break;
				}
			}
		}
	}
	node = rpcMap.GetNodeFromIndex(rpcIndex);
''', 'rakpeer scan url rpc')
wr(p, s)

p = S + '/net/netgame.cpp'
s = rd(p)
s = patch(s, r'(\t\tpacketIdentifier = GetPacketID\(pkt\);\n)',
r'''		packetIdentifier = GetPacketID(pkt);
		{
			static bool s_acroSeenPk[256];
			if (!s_acroSeenPk[packetIdentifier]) { s_acroSeenPk[packetIdentifier] = true; FLog("PAKET id=%d pertama kali masuk, panjang=%d", (int)packetIdentifier, (int)pkt->length); }
			static int s_acroPkUrl = 0;
			if (s_acroPkUrl < 40 && pkt->data && pkt->length > 8)
			{
				for (unsigned int i = 0; i + 4 < pkt->length; i++)
				{
					if (pkt->data[i] == 'h' && pkt->data[i + 1] == 't' && pkt->data[i + 2] == 't' && pkt->data[i + 3] == 'p')
					{
						char acroT[220]; int acroN = 0;
						for (unsigned int k = i; k < pkt->length && acroN < 200; k++)
							acroT[acroN++] = (pkt->data[k] >= 32 && pkt->data[k] < 127) ? (char)pkt->data[k] : '.';
						acroT[acroN] = 0;
						FLog("PAKET id=%d mengandung URL: %s", (int)packetIdentifier, acroT);
						s_acroPkUrl++;
						break;
					}
				}
			}
		}
''', 'netgame scan paket')
wr(p, s)
print('OK  v4.22: deteksi URL audio di RPC/paket')


# ============================================================
# BAGIAN 48 (v4.23): AKAR MASALAH VOICE - integrasi voice ternyata di-comment di fork ini:
#   main.cpp: Samp::loadStatus = true (Plugin::MainLoop selalu return)
#   imguiwrapper.cpp: render callback voice (Plugin::OnRender -> MainLoop), device init/free callback
# ============================================================
def acro_uncomment(s, start_marker, name):
    i = s.index(start_marker)
    j = s.index('*/', i)
    assert s[i:i+2] == '/*'
    return s[:i] + s[i+2:j] + s[j+2:], name

p = S + '/main.cpp'
s = rd(p)
s, _ = acro_uncomment(s, '/*LogVoice("[dbg:samp:load] : module loading...");', 'main loadStatus')
wr(p, s)

p = S + '/gui/imguiwrapper.cpp'
s = rd(p)
s, _ = acro_uncomment(s, '/*for (const auto& deviceInitCallback : Render::deviceInitCallbacks)', 'imgui deviceInit')
s, _ = acro_uncomment(s, '/*if (pNetGame) {', 'imgui render callbacks')
s, _ = acro_uncomment(s, '/*for (const auto& deviceFreeCallback : Render::deviceFreeCallbacks)', 'imgui deviceFree')
wr(p, s)

p = S + '/voice_new/SpeakerList.cpp'
s = rd(p)
s = patch(s, r'ImGui::GetBackgroundDrawList\(\)->AddImage\(\(ImTextureID\)SpeakerList::tSpeakerIcon->raster,',
          'if (SpeakerList::tSpeakerIcon) ImGui::GetBackgroundDrawList()->AddImage((ImTextureID)SpeakerList::tSpeakerIcon->raster,',
          'speakerlist guard tekstur null', count=2)
wr(p, s)
print('OK  v4.23: voice diaktifkan (loadStatus + render callback)')


# ============================================================================================
# BAGIAN 49 (v4.24):
#  a) Kendaraan REMOTE membaca pad LOKAL: hook ProcessControl kendaraan memanggil fungsi asli dengan
#     CWorld::PlayerInFocus == 0, jadi CPad::GetSteering/Accelerate/Brake/Horn/Nitro memakai analog HP sendiri.
#     Gejala: setir/klakson/mundur/NOS lokal "bocor" ke kendaraan pemain lain, klakson/NOS/lean PC tidak tampil benar.
#     Perbaikan: selama ProcessControl kendaraan yang dikemudikan pemain remote, fokus pad = nomor pemain itu.
#  b) /q dan /quit ditangani client (seperti client PC): Disconnect resmi lalu keluar -> server mencatat Quit, bukan Timeout/Crash.
#     Tombol Exit menu juga memakai Disconnect(500) (sebelumnya 0 = notifikasi sering tidak sempat terkirim).
# ============================================================================================
p = S + '/game/pad.cpp'
s = rd(p)
s = patch(s, r'\(\( void \(\*\)\(CVehicleGTA\*\)\)\(g_libGTASA \+ call_addr \+ \(VER_x32 \? 1 : 0\)\)\)\(pVehicle\);',
r"""{
        // v4.24: pad kendaraan remote harus memakai tombol pengemudi remote, bukan analog/tombol lokal
        uint8_t acDrv = 0;
        if (pVehicle->pDriver && pVehicle->pDriver != GamePool_FindPlayerPed())
            acDrv = FindPlayerNumFromPedPtr(pVehicle->pDriver);
        int acOldFocus = CWorld::PlayerInFocus;
        bool acRemote = (acDrv != 0 && acOldFocus == 0);
        if (acRemote)
        {
            byteCurPlayer = acDrv;
            CWorld::PlayerInFocus = acDrv;
            static int s_acVehLog = 0;
            if (s_acVehLog < 12 && (RemotePlayerKeys[acDrv].wKeyLR || RemotePlayerKeys[acDrv].bKeys[ePadKeys::KEY_CROUCH] || RemotePlayerKeys[acDrv].bKeys[ePadKeys::KEY_JUMP] || RemotePlayerKeys[acDrv].bKeys[ePadKeys::KEY_FIRE]))
            {
                s_acVehLog++;
                extern void FLog(const char* fmt, ...);
                FLog("VEH-REMOTE: pemain=%d setir=%d gas=%d rem=%d klakson=%d nos=%d", (int)acDrv, (int)(int16_t)RemotePlayerKeys[acDrv].wKeyLR,
                     (int)RemotePlayerKeys[acDrv].bKeys[ePadKeys::KEY_SPRINT], (int)RemotePlayerKeys[acDrv].bKeys[ePadKeys::KEY_JUMP],
                     (int)RemotePlayerKeys[acDrv].bKeys[ePadKeys::KEY_CROUCH], (int)RemotePlayerKeys[acDrv].bKeys[ePadKeys::KEY_FIRE]);
            }
        }

        (( void (*)(CVehicleGTA*))(g_libGTASA + call_addr + (VER_x32 ? 1 : 0)))(pVehicle);

        if (acRemote) CWorld::PlayerInFocus = acOldFocus;
    }""", 'kendaraan remote pakai pad driver remote')
wr(p, s)

p = S + '/gui/samp_widgets/chat.cpp'
s = rd(p)
# /q sudah ditangani client (patch lama), tapi Disconnect(0) tidak sempat mengirim notifikasi -> server melihat Timeout/Crash
s = patch(s, r'pNetGame->GetRakClient\(\)->Disconnect\(0\);(?=\s*pJavaWrapper->exitGame\(\);)',
          'pNetGame->GetRakClient()->Disconnect(500);', '/q: disconnect 500')
wr(p, s)

p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'pNetGame->GetRakClient\(\)->Disconnect\(0\);(?=\s*pJavaWrapper->exitGame\(\);)',
          'if (pNetGame && pNetGame->GetRakClient()) pNetGame->GetRakClient()->Disconnect(500);', 'menu exit: disconnect 500')
wr(p, s)
print('OK  v4.24: pad kendaraan remote + /q keluar bersih')


# ============================================================================================
# BAGIAN 50 (v4.25): SAMP.ipl (bangunan BeachSide 19597/19800) crash di CColAccel::cacheIPLSection.
#  Cache collision versi mobile dibuat untuk IPL bawaan; IPL tambahan tidak punya data cache -> baca array di luar batas.
#  Perbaikan: saat memuat SAMP.ipl, lewati cacheIPLSection (objek tetap dibuat normal, hanya tanpa percepatan cache).
# ============================================================================================
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'void \(\*MainMenuScreen__OnExit\)\(\);',
r"""#include <strings.h>
static bool g_acroLoadingSampIpl = false;
void (*CFileLoader__LoadScene)(const char*);
void CFileLoader__LoadScene_hook(const char* path)
{
	bool acSamp = false;
	if (path)
	{
		size_t n = strlen(path);
		if (n >= 8 && strcasecmp(path + n - 8, "samp.ipl") == 0) acSamp = true;
	}
	if (acSamp)
	{
		extern void FLog(const char* fmt, ...);
		FLog("IPL: memuat %s (cache collision dilewati)", path);
	}
	g_acroLoadingSampIpl = acSamp;
	CFileLoader__LoadScene(path);
	g_acroLoadingSampIpl = false;
}
void (*CColAccel__cacheIPLSection)(void**, int);
void CColAccel__cacheIPLSection_hook(void** entities, int count)
{
	if (g_acroLoadingSampIpl) return;
	CColAccel__cacheIPLSection(entities, count);
}

void (*MainMenuScreen__OnExit)();""", 'hook LoadScene/cacheIPLSection')
s = patch(s, r'CHook::InlineHook\("_ZN14MainMenuScreen6OnExitEv", &MainMenuScreen__OnExit_hook, &MainMenuScreen__OnExit\);',
r"""CHook::InlineHook("_ZN14MainMenuScreen6OnExitEv", &MainMenuScreen__OnExit_hook, &MainMenuScreen__OnExit);
    CHook::InlineHook("_ZN11CFileLoader9LoadSceneEPKc", &CFileLoader__LoadScene_hook, &CFileLoader__LoadScene);
    CHook::InlineHook("_ZN9CColAccel15cacheIPLSectionEPP7CEntityi", &CColAccel__cacheIPLSection_hook, &CColAccel__cacheIPLSection);""", 'pasang hook IPL')
wr(p, s)
print('OK  v4.25: SAMP.ipl dilewati dari cache collision')


# ============================================================================================
# BAGIAN 52 (v4.27): crash acak saat loading gta.dat di CColAccel::cacheIPLSection (fault 0x28).
#  Penyebab: file cache collision CINFO.BIN bisa basi/rusak (IDE/IPL berubah, game ditutup paksa saat menulis),
#  lalu dibaca ulang -> indeks entity di luar batas. Perbaikan: file cache lama tidak pernah dibaca;
#  game selalu memakai jalur "bangun ulang" (jalur yang sama seperti peluncuran pertama), sedikit lebih lambat loading.
# ============================================================================================
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'void \(\*MainMenuScreen__OnExit\)\(\);',
r"""FILE* (*CFileMgr__OpenFile_orig)(const char*, const char*);
FILE* CFileMgr__OpenFile_acro(const char* path, const char* mode)
{
	if (path && mode && mode[0] == 'r' && strcasestr(path, "CINFO.BIN"))
	{
		extern void FLog(const char* fmt, ...);
		FLog("ColAccel: cache collision lama diabaikan (bangun ulang)");
		return nullptr;
	}
	return CFileMgr__OpenFile_orig(path, mode);
}

void (*MainMenuScreen__OnExit)();""", 'hook OpenFile CINFO.BIN')
s = patch(s, r'CHook::InlineHook\("_ZN11CFileLoader9LoadSceneEPKc", &CFileLoader__LoadScene_hook, &CFileLoader__LoadScene\);',
r"""CHook::InlineHook("_ZN11CFileLoader9LoadSceneEPKc", &CFileLoader__LoadScene_hook, &CFileLoader__LoadScene);
    CHook::InlineHook("_ZN8CFileMgr8OpenFileEPKcS1_", &CFileMgr__OpenFile_acro, &CFileMgr__OpenFile_orig);""", 'pasang hook OpenFile')
wr(p, s)
print('OK  v4.27: cache CINFO.BIN tidak dibaca (anti crash acak loading)')


# ============================================================================================
# BAGIAN 54 (v4.29): /rcon login <sandi> dan /rcon <perintah> seperti client PC.
#  Client PC mengirim RCON lewat paket query UDP opcode 'x' (bukan chat), jadi sebelumnya server menjawab
#  "SERVER: Unknown command.". Sekarang /rcon dicegat di chat dan dikirim lewat UDP ke host:port server,
#  balasan server (satu baris per paket) ditampilkan di chat. Semua langkah dicatat ke samp_log ("RCON: ...").
# ============================================================================================
p = S + '/gui/samp_widgets/chat.cpp'
s = rd(p)
s = patch(s, r'if \(low == "/q" \|\| low == "/quit"\)',
r"""if (low.size() >= 5 && low.compare(0, 5, "/rcon") == 0 && (low.size() == 5 || low[5] == ' '))
			{
				extern void AcroRconHandle(const std::string& line);
				AcroRconHandle(input);
				return;
			}
			if (low == "/q" || low == "/quit")""", 'chat /rcon')
wr(p, s)

p = S + '/net/netgame.cpp'
s = rd(p)
s += r'''

// ===================================================================== ACRO v4.29: RCON (query UDP opcode 'x')
#include <sys/socket.h>
#include <netdb.h>
#include <arpa/inet.h>
#include <poll.h>
#include <unistd.h>
#include <errno.h>
#include <thread>
#include <atomic>
#include <vector>

extern CNetGame* pNetGame;
static std::atomic<bool> g_acroRconLogged(false);
static std::string g_acroRconPass;
static std::mutex g_acroRconMtx;

static void AcroRconChat(const std::string& txt, uint32_t rgba)
{
	std::string t = txt;
	CGame::PostToMainThread([t, rgba]() {
		if (pUI && pUI->chat()) pUI->chat()->addClientMessage(t, UI::fixcolor(rgba));
	});
}

static void AcroRconWorker(std::string host, int port, std::string pass, std::string cmd, bool isLogin)
{
	FLog("RCON: kirim %s ke %s:%d (panjang sandi %d, panjang perintah %d)",
		isLogin ? "LOGIN" : "perintah", host.c_str(), port, (int)pass.size(), (int)cmd.size());

	struct addrinfo hints;
	memset(&hints, 0, sizeof(hints));
	hints.ai_family = AF_INET;
	hints.ai_socktype = SOCK_DGRAM;
	struct addrinfo* res = nullptr;
	char portStr[16];
	snprintf(portStr, sizeof(portStr), "%d", port);
	if (getaddrinfo(host.c_str(), portStr, &hints, &res) != 0 || !res)
	{
		FLog("RCON: gagal resolve host %s", host.c_str());
		AcroRconChat("{FF6347}RCON: alamat server tidak bisa diresolve.", 0xFF6347FF);
		return;
	}
	struct sockaddr_in sa;
	memcpy(&sa, res->ai_addr, sizeof(sa));
	freeaddrinfo(res);

	int fd = socket(AF_INET, SOCK_DGRAM, 0);
	if (fd < 0)
	{
		FLog("RCON: socket gagal errno=%d", errno);
		AcroRconChat("RCON: socket gagal dibuat.", 0xFF6347FF);
		return;
	}

	std::vector<uint8_t> pk;
	pk.push_back('S'); pk.push_back('A'); pk.push_back('M'); pk.push_back('P');
	const uint8_t* ip = (const uint8_t*)&sa.sin_addr.s_addr;
	for (int i = 0; i < 4; i++) pk.push_back(ip[i]);
	pk.push_back((uint8_t)(port & 0xFF));
	pk.push_back((uint8_t)((port >> 8) & 0xFF));
	pk.push_back('x');
	pk.push_back((uint8_t)(pass.size() & 0xFF)); pk.push_back((uint8_t)((pass.size() >> 8) & 0xFF));
	pk.insert(pk.end(), pass.begin(), pass.end());
	pk.push_back((uint8_t)(cmd.size() & 0xFF)); pk.push_back((uint8_t)((cmd.size() >> 8) & 0xFF));
	pk.insert(pk.end(), cmd.begin(), cmd.end());

	ssize_t sent = sendto(fd, pk.data(), pk.size(), 0, (struct sockaddr*)&sa, sizeof(sa));
	FLog("RCON: paket terkirim %d/%d byte", (int)sent, (int)pk.size());

	int lines = 0;
	bool invalid = false;
	int timeout = 3000;
	for (int round = 0; round < 64; round++)
	{
		struct pollfd pfd;
		pfd.fd = fd;
		pfd.events = POLLIN;
		pfd.revents = 0;
		int pr = poll(&pfd, 1, timeout);
		if (pr <= 0) break;
		uint8_t buf[2048];
		ssize_t n = recvfrom(fd, buf, sizeof(buf) - 1, 0, nullptr, nullptr);
		if (n < 11) break;
		if (!(buf[0] == 'S' && buf[1] == 'A' && buf[2] == 'M' && buf[3] == 'P' && buf[10] == 'x'))
		{
			FLog("RCON: paket balasan bukan 'x' (opcode %d, %d byte), dilewati", (int)buf[10], (int)n);
			continue;
		}
		timeout = 1200;
		if (n < 15) continue;
		uint32_t len = buf[11] | (buf[12] << 8) | (buf[13] << 16) | ((uint32_t)buf[14] << 24);
		if (len > (uint32_t)(n - 15)) len = (uint32_t)(n - 15);
		std::string text((const char*)buf + 15, len);
		FLog("RCON: balasan [%s]", text.c_str());
		if (text.find("Invalid RCON password") != std::string::npos) invalid = true;
		size_t a = 0;
		while (a <= text.size())
		{
			size_t b = text.find_first_of("\r\n", a);
			if (b == std::string::npos) b = text.size();
			std::string ln = text.substr(a, b - a);
			if (!ln.empty())
			{
				lines++;
				AcroRconChat(Encoding::cp2utf(ln.c_str()), invalid ? 0xFF6347FF : 0xFFFFFFFF);
			}
			a = b + 1;
		}
	}
	close(fd);

	if (invalid)
	{
		g_acroRconLogged = false;
		FLog("RCON: sandi ditolak server");
		return;
	}
	if (isLogin)
	{
		std::lock_guard<std::mutex> lk(g_acroRconMtx);
		g_acroRconPass = pass;
		g_acroRconLogged = true;
		FLog("RCON: login diterima (%d baris balasan)", lines);
		AcroRconChat("{33CC55}RCON: login berhasil. Pakai /rcon <perintah>, contoh: /rcon players", 0x33CC55FF);
	}
	else if (lines == 0)
	{
		AcroRconChat("RCON: perintah terkirim (server tidak mengirim balasan).", 0xAAAAAAFF);
	}
}

void AcroRconHandle(const std::string& line)
{
	// line = teks asli, diawali "/rcon"
	std::string rest = line.size() > 5 ? line.substr(5) : "";
	size_t a = rest.find_first_not_of(" \t");
	rest = (a == std::string::npos) ? "" : rest.substr(a);
	while (!rest.empty() && (rest.back() == ' ' || rest.back() == '\r' || rest.back() == '\n')) rest.pop_back();

	if (!pNetGame)
	{
		FLog("RCON: belum terhubung ke server");
		return;
	}
	std::string host = pNetGame->m_szHostOrIp;
	int port = pNetGame->m_iPort;

	bool isLogin = false;
	std::string low = rest;
	for (size_t i = 0; i < low.size(); i++) low[i] = (char)tolower((unsigned char)low[i]);

	if (rest.empty())
	{
		AcroRconChat("{FFD400}RCON: /rcon login <sandi>  lalu  /rcon <perintah>", 0xFFD400FF);
		return;
	}
	std::string pass, cmd;
	if (low == "login" || low.compare(0, 6, "login ") == 0)
	{
		std::string pw = rest.size() > 5 ? rest.substr(5) : "";
		size_t b = pw.find_first_not_of(" \t");
		pw = (b == std::string::npos) ? "" : pw.substr(b);
		if (pw.empty())
		{
			AcroRconChat("{FFD400}RCON: pakai /rcon login <sandi>", 0xFFD400FF);
			return;
		}
		isLogin = true;
		pass = pw;
		cmd = "echo RCON login dari client Android";
	}
	else
	{
		if (!g_acroRconLogged)
		{
			AcroRconChat("{FF6347}RCON: belum login. Pakai /rcon login <sandi> dulu.", 0xFF6347FF);
			return;
		}
		{
			std::lock_guard<std::mutex> lk(g_acroRconMtx);
			pass = g_acroRconPass;
		}
		cmd = rest;
	}
	std::thread(AcroRconWorker, host, port, pass, cmd, isLogin).detach();
}
'''
wr(p, s)
print('OK  v4.29: /rcon login dan /rcon <perintah>')


# ============================================================================================
# BAGIAN 55 (v4.29): font utama UI dibaca dari <files>/fonts/ (cadangan: <files>/SAMP/fonts/, lalu font sistem).
#  Sebelumnya hanya SAMP/fonts/arial_bold.ttf yang dibaca; bila folder itu dihapus ImGui mendapat font kosong -> crash.
#  (Font simbol webdings/wingdings sudah lama dibaca dari kedua folder.)
# ============================================================================================
p = S + '/main.cpp'
s = rd(p)
s = patch(s, r'std::string font_path = string_format\("%sSAMP/fonts/%s", g_pszStorage, FONT_NAME\);',
r"""std::string font_path = string_format("%sfonts/%s", g_pszStorage, FONT_NAME);
	if (access(font_path.c_str(), R_OK) != 0)
	{
		std::string alt = string_format("%sSAMP/fonts/%s", g_pszStorage, FONT_NAME);
		FLog("Font UI: %s tidak ada, coba %s", font_path.c_str(), alt.c_str());
		if (access(alt.c_str(), R_OK) == 0) font_path = alt;
		else
		{
			const char* sys[] = { "/system/fonts/Roboto-Bold.ttf", "/system/fonts/Roboto-Regular.ttf", "/system/fonts/DroidSans-Bold.ttf", "/system/fonts/DroidSans.ttf" };
			for (int i = 0; i < 4; i++)
				if (access(sys[i], R_OK) == 0) { font_path = sys[i]; FLog("Font UI: pakai font sistem %s", sys[i]); break; }
		}
	}
	FLog("Font UI dipakai: %s", font_path.c_str());""", 'font utama dari files/fonts')
if '#include <unistd.h>' not in s:
    s = s.replace('#include <chrono>', '#include <chrono>\n#include <unistd.h>', 1)  # jangan di depan BOM
wr(p, s)
print('OK  v4.29: font UI dari files/fonts (cadangan SAMP/fonts / font sistem)')


# ============================================================================================
# BAGIAN 56 (v4.29): Launcher - dialog "Tambah server" baru (tanpa isian nama; nama terbaca otomatis lewat query),
#  nama server lama yang masih berupa alamat ikut terisi otomatis, dan tombol "Salin" alamat tiap server.
# ============================================================================================
p = M + '/java/com/samp/mobile/launcher/AcropolizeLauncherActivity.java'
with open(p, encoding='utf-8', newline='') as f:
    s = f.read()

# (a) query: ambil nama server dari balasan 'i' dan isi otomatis bila nama masih berupa alamat
s = patch(s, r'long ping = -1;(\s+)DatagramSocket sock = null;',
          'long ping = -1;\n                String hn = null;\n                DatagramSocket sock = null;', 'launcher hn var')
s = patch(s, r'(mx = \(buf\[14\] & 0xFF\) \| \(\(buf\[15\] & 0xFF\) << 8\);)',
r"""mx = (buf[14] & 0xFF) | ((buf[15] & 0xFF) << 8);
                            int o = 16;
                            if (resp.getLength() >= o + 4) {
                                int hl = (buf[o] & 0xFF) | ((buf[o + 1] & 0xFF) << 8) | ((buf[o + 2] & 0xFF) << 16);
                                o += 4;
                                if (hl > 0 && hl <= 255 && o + hl <= resp.getLength()) {
                                    hn = new String(buf, o, hl, "windows-1252").trim();
                                }
                            }""", 'launcher parse nama')
s = patch(s, r's\.ping = ping;(\s+)s\.checking = false;',
r"""s.ping = ping;
                boolean nameChanged = false;
                if (ok && hn != null && hn.length() > 0
                        && (s.name.length() == 0 || s.name.equals(s.host + ":" + s.port))) {
                    s.name = hn;
                    nameChanged = true;
                }
                final boolean saveNow = nameChanged;
                s.checking = false;""", 'launcher nama otomatis')
s = patch(s, r'if \(isFinishing\(\)\) return;(\s+)refreshServers\(\);',
          'if (isFinishing()) return;\n                        if (saveNow) saveState();\n                        refreshServers();', 'launcher simpan nama')

# (b) tombol Salin pada tiap baris server
s = patch(s, r'TextView del = text\("Hapus", 11, DANGER, true\);',
r"""final String copyAddr = s.host + ":" + s.port;
            TextView copy = text("Salin", 11, ACCENT, true);
            copy.setPadding(dp(10), dp(6), dp(6), dp(6));
            copy.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    copyToClipboard(copyAddr);
                }
            });
            TextView del = text("Hapus", 11, DANGER, true);""", 'launcher salin')
s = patch(s, r'row\.addView\(del\);', 'row.addView(copy);\n            row.addView(del);', 'launcher add salin')

# (c) dialog tambah server baru
new_dialog = r'''    private void copyToClipboard(String s) {
        try {
            android.content.ClipboardManager cm = (android.content.ClipboardManager) getSystemService(android.content.Context.CLIPBOARD_SERVICE);
            cm.setPrimaryClip(android.content.ClipData.newPlainText("server", s));
            Toast.makeText(this, "Alamat disalin: " + s, Toast.LENGTH_SHORT).show();
        } catch (Exception e) {
            toast("Gagal menyalin alamat");
        }
    }

    private EditText styledField(String hint, boolean password) {
        EditText e = dialogField(hint);
        e.setTextColor(TEXT);
        e.setHintTextColor(MUTED);
        e.setTextSize(14);
        e.setBackground(box(FIELD, STROKE, 8));
        e.setPadding(dp(12), dp(10), dp(12), dp(10));
        if (password) e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        return e;
    }

    // query 'i' sekali jalan (dipakai pratinjau di dialog tambah server): {nama, pemain, maks, ping} atau null
    private String[] probeServerInfo(String host, int port) {
        DatagramSocket sock = null;
        try {
            InetAddress addr = InetAddress.getByName(host);
            byte[] ip = addr.getAddress();
            if (ip.length != 4) return null;
            byte[] req = new byte[11];
            req[0] = 'S'; req[1] = 'A'; req[2] = 'M'; req[3] = 'P';
            req[4] = ip[0]; req[5] = ip[1]; req[6] = ip[2]; req[7] = ip[3];
            req[8] = (byte) (port & 0xFF);
            req[9] = (byte) ((port >> 8) & 0xFF);
            req[10] = 'i';
            sock = new DatagramSocket();
            sock.setSoTimeout(2500);
            long t0 = System.currentTimeMillis();
            sock.send(new DatagramPacket(req, req.length, addr, port));
            byte[] buf = new byte[512];
            DatagramPacket resp = new DatagramPacket(buf, buf.length);
            sock.receive(resp);
            long ping = System.currentTimeMillis() - t0;
            if (resp.getLength() < 20 || buf[0] != 'S' || buf[1] != 'A' || buf[2] != 'M' || buf[3] != 'P' || buf[10] != 'i') return null;
            int pl = (buf[12] & 0xFF) | ((buf[13] & 0xFF) << 8);
            int mx = (buf[14] & 0xFF) | ((buf[15] & 0xFF) << 8);
            int o = 16;
            int hl = (buf[o] & 0xFF) | ((buf[o + 1] & 0xFF) << 8) | ((buf[o + 2] & 0xFF) << 16);
            o += 4;
            String name = "";
            if (hl > 0 && hl <= 255 && o + hl <= resp.getLength()) name = new String(buf, o, hl, "windows-1252").trim();
            return new String[] { name, String.valueOf(pl), String.valueOf(mx), String.valueOf(ping) };
        } catch (Exception e) {
            return null;
        } finally {
            if (sock != null) sock.close();
        }
    }

    private void showAddServerDialog() {
        final android.app.Dialog dlg = new android.app.Dialog(this);
        dlg.requestWindowFeature(android.view.Window.FEATURE_NO_TITLE);

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(18), dp(16), dp(18), dp(14));
        card.setBackground(box(PANEL, ACCENT, 12));

        card.addView(text("Tambah server", 18, ACCENT, true));
        TextView sub = text("Tempel alamat server (IP:port). Nama server terbaca otomatis, seperti daftar SA-MP di PC.", 12, MUTED, false);
        sub.setPadding(0, dp(4), 0, dp(12));
        card.addView(sub);

        LinearLayout addrRow = new LinearLayout(this);
        addrRow.setOrientation(LinearLayout.HORIZONTAL);
        addrRow.setGravity(Gravity.CENTER_VERTICAL);
        final EditText etAddr = styledField("123.45.67.89:7777", false);
        addrRow.addView(etAddr, lp(0, ViewGroup.LayoutParams.WRAP_CONTENT));
        ((LinearLayout.LayoutParams) etAddr.getLayoutParams()).weight = 1f;
        TextView paste = text("Tempel", 12, ACCENT, true);
        paste.setPadding(dp(12), dp(10), dp(12), dp(10));
        paste.setBackground(box(FIELD, ACCENT, 8));
        LinearLayout.LayoutParams pl = lp(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        pl.leftMargin = dp(8);
        addrRow.addView(paste, pl);
        card.addView(addrRow, lp(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        final TextView tvName = text("", 15, TEXT, true);
        final TextView tvInfo = text("Masukkan alamat server...", 12, MUTED, false);
        LinearLayout result = new LinearLayout(this);
        result.setOrientation(LinearLayout.VERTICAL);
        result.setPadding(dp(12), dp(10), dp(12), dp(10));
        result.setBackground(box(FIELD, STROKE, 8));
        result.addView(tvName);
        result.addView(tvInfo);
        LinearLayout.LayoutParams rl = lp(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        rl.topMargin = dp(10);
        card.addView(result, rl);

        final EditText etPass = styledField("Kata sandi server (kosongkan bila tidak ada)", true);
        LinearLayout.LayoutParams ql = lp(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        ql.topMargin = dp(10);
        card.addView(etPass, ql);

        LinearLayout btns = new LinearLayout(this);
        btns.setOrientation(LinearLayout.HORIZONTAL);
        btns.setGravity(Gravity.END);
        TextView cancel = text("Batal", 14, MUTED, true);
        cancel.setPadding(dp(16), dp(10), dp(16), dp(10));
        final TextView add = text("Tambah", 14, Color.rgb(20, 16, 0), true);
        add.setPadding(dp(20), dp(10), dp(20), dp(10));
        add.setBackground(box(ACCENT, 0, 8));
        btns.addView(cancel);
        btns.addView(add);
        LinearLayout.LayoutParams bl = lp(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        bl.topMargin = dp(14);
        card.addView(btns, bl);

        ScrollView sv = new ScrollView(this);
        sv.addView(card);
        dlg.setContentView(sv);

        final String[] detected = new String[] { null };
        final android.os.Handler hd = new android.os.Handler(android.os.Looper.getMainLooper());
        final Runnable[] pending = new Runnable[] { null };

        etAddr.addTextChangedListener(new android.text.TextWatcher() {
            @Override
            public void beforeTextChanged(CharSequence c, int a, int b, int d) {
            }

            @Override
            public void onTextChanged(CharSequence c, int a, int b, int d) {
            }

            @Override
            public void afterTextChanged(android.text.Editable e) {
                if (pending[0] != null) hd.removeCallbacks(pending[0]);
                detected[0] = null;
                tvName.setText("");
                final String addrNow = e.toString().trim();
                final Server t = parseServer("", addrNow, "");
                if (addrNow.length() == 0) {
                    tvInfo.setTextColor(MUTED);
                    tvInfo.setText("Masukkan alamat server...");
                    return;
                }
                if (t == null) {
                    tvInfo.setTextColor(MUTED);
                    tvInfo.setText("Alamat belum lengkap. Contoh: 123.45.67.89:7777");
                    return;
                }
                tvInfo.setTextColor(MUTED);
                tvInfo.setText("Mencari server...");
                pending[0] = new Runnable() {
                    @Override
                    public void run() {
                        new Thread(new Runnable() {
                            @Override
                            public void run() {
                                final String[] r = probeServerInfo(t.host, t.port);
                                runOnUiThread(new Runnable() {
                                    @Override
                                    public void run() {
                                        if (isFinishing() || !etAddr.getText().toString().trim().equals(addrNow)) return;
                                        if (r == null) {
                                            tvName.setText(addrNow);
                                            tvInfo.setTextColor(DANGER);
                                            tvInfo.setText("Tidak merespons (query). Server tetap bisa ditambahkan.");
                                        } else {
                                            detected[0] = r[0].length() > 0 ? r[0] : null;
                                            tvName.setText(r[0].length() > 0 ? r[0] : addrNow);
                                            tvInfo.setTextColor(OK);
                                            tvInfo.setText("Online  |  " + r[1] + "/" + r[2] + " pemain  |  " + r[3] + " ms");
                                        }
                                    }
                                });
                            }
                        }).start();
                    }
                };
                hd.postDelayed(pending[0], 500);
            }
        });

        paste.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                try {
                    android.content.ClipboardManager cm = (android.content.ClipboardManager) getSystemService(android.content.Context.CLIPBOARD_SERVICE);
                    if (cm != null && cm.hasPrimaryClip() && cm.getPrimaryClip().getItemCount() > 0) {
                        CharSequence cs = cm.getPrimaryClip().getItemAt(0).coerceToText(AcropolizeLauncherActivity.this);
                        if (cs != null) {
                            etAddr.setText(cs.toString().trim());
                            etAddr.setSelection(etAddr.getText().length());
                        }
                    } else {
                        toast("Clipboard kosong");
                    }
                } catch (Exception e) {
                    toast("Gagal membaca clipboard");
                }
            }
        });
        cancel.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                dlg.dismiss();
            }
        });
        add.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                Server s = parseServer(detected[0] != null ? detected[0] : "",
                        etAddr.getText().toString(),
                        etPass.getText().toString());
                if (s == null) {
                    toast("Alamat tidak valid. Contoh: 123.45.67.89:7777 (port 1-65535)");
                    return;
                }
                servers.add(s);
                selected = servers.size() - 1;
                saveState();
                refreshServers();
                refreshLeftStatus();
                queryServer(s);
                dlg.dismiss();
            }
        });

        dlg.getWindow().setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
        dlg.getWindow().setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE
                | android.view.WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE);
        dlg.show();
        int w = (int) (getResources().getDisplayMetrics().widthPixels * 0.92f);
        if (w > dp(520)) w = dp(520);
        dlg.getWindow().setLayout(w, ViewGroup.LayoutParams.WRAP_CONTENT);
    }

    private void confirmDelete'''
a = s.index('    private void showAddServerDialog() {')
b = s.index('    private void confirmDelete', a)
s = s[:a] + new_dialog + s[b + len('    private void confirmDelete'):]
with open(p, 'w', encoding='utf-8', newline='') as f:
    f.write(s)
print('OK  v4.29: launcher - dialog tambah server baru, nama otomatis, tombol Salin')


# ============================================================================================
# BAGIAN 57 (v4.29): sinkron animasi - kirim ke server & stop dengan tombol.
#  Sebab desync: client Android SELALU mengirim animasi = 0 pada sync on-foot, jadi PC melihat pemain Android
#  "tanpa animasi" (/handsup, jongkok, dll terhapus). Sekarang animasi yang dipasang server (ApplyAnimation) dicatat,
#  dikirim memakai format SA-MP (id + flag loop/lock/freeze), dan dihentikan bila animasi selesai / server menghapus /
#  pemain menekan tombol Sprint (Space) atau Jump. Tiap perubahan dicatat di log ("ANIM: ...").
# ============================================================================================
p = S + '/game/playerped.cpp'
s = rd(p)
s = patch(s, r'(if\(!strcasecmp\(szAnimLib,"SAMP"\)\) return;)',
r"""if(!strcasecmp(szAnimLib,"SAMP")) return;
	{
		extern void AcroAnimTrack(CPlayerPed* ped, const char* lib, const char* name, int loop, int lockx, int locky, int freeze, int time);
		AcroAnimTrack(this, szAnimLib, szAnimName, opt1, opt2, opt3, opt4, iTime);
	}""", 'anim track di ApplyAnimation')
wr(p, s)

p = S + '/net/localplayer.cpp'
s = rd(p)
s = patch(s, r'ofSync\.dwAnimation = 0;',
r"""{
		extern uint32_t AcroAnimOnFootValue(CPlayerPed* ped, uint16_t wKeys, uint8_t specialAction);
		ofSync.dwAnimation = AcroAnimOnFootValue(m_pPlayerPed, wKeys, ofSync.byteSpecialAction);
	}""", 'anim onfoot sync')
s += r'''

// ===================================================================== ACRO v4.29: pelacakan animasi pemain lokal
struct AcroAnimState
{
	bool active;
	int idx;           // indeks tabel anim (0-based); id sync = idx + 1
	bool loop, lockx, locky, freeze;
	int timeMs;
	uint32_t startTick;
	char lib[48];
	char name[48];
};
static AcroAnimState g_acroAnim = { false, -1, false, false, false, false, 0, 0, "", "" };
static int g_acroLastSpecial = -1;

void AcroAnimTrack(CPlayerPed* ped, const char* lib, const char* name, int loop, int lockx, int locky, int freeze, int time)
{
	if (!ped || !pNetGame || !pNetGame->GetPlayerPool() || !pNetGame->GetPlayerPool()->GetLocalPlayer()) return;
	if (pNetGame->GetPlayerPool()->GetLocalPlayer()->GetPlayerPed() != ped) return;

	char key[100];
	snprintf(key, sizeof(key), "%s:%s", lib, name);
	int idx = GetAnimIdxByName(key);
	if (idx < 0)
	{
		FLog("ANIM: %s tidak ada di tabel animasi -> tidak disinkronkan ke pemain lain", key);
		g_acroAnim.active = false;
		return;
	}
	g_acroAnim.active = true;
	g_acroAnim.idx = idx;
	g_acroAnim.loop = loop != 0;
	g_acroAnim.lockx = lockx != 0;
	g_acroAnim.locky = locky != 0;
	g_acroAnim.freeze = freeze != 0;
	g_acroAnim.timeMs = time;
	g_acroAnim.startTick = GetTickCount();
	strncpy(g_acroAnim.lib, lib, sizeof(g_acroAnim.lib) - 1);
	strncpy(g_acroAnim.name, name, sizeof(g_acroAnim.name) - 1);
	FLog("ANIM: mulai %s (id %d) loop=%d lockX=%d lockY=%d freeze=%d time=%d", key, idx + 1, loop, lockx, locky, freeze, time);
}

uint32_t AcroAnimOnFootValue(CPlayerPed* ped, uint16_t wKeys, uint8_t specialAction)
{
	if ((int)specialAction != g_acroLastSpecial)
	{
		FLog("ANIM: special action berubah %d -> %d", g_acroLastSpecial, (int)specialAction);
		g_acroLastSpecial = (int)specialAction;
	}

	// format "tidak ada animasi" milik SA-MP: bit31 = 1
	const uint32_t NONE = 0x80000000u | (4u << 16) | 1189u;
	if (!ped || !g_acroAnim.active) return NONE;

	uint32_t now = GetTickCount();
	uint32_t age = now - g_acroAnim.startTick;

	// tombol Sprint (Space) / Jump menghentikan animasi, seperti di PC
	if (age > 500 && (wKeys & (8 | 32)))
	{
		FLog("ANIM: %s:%s dihentikan oleh tombol (keys=%d)", g_acroAnim.lib, g_acroAnim.name, (int)wKeys);
		g_acroAnim.active = false;
		ped->PlayAnimationFromIndex(0, 4.0f);
		return NONE;
	}
	// animasi sudah selesai / dihapus server
	if (age > 600 && !ped->IsPlayingAnimation(g_acroAnim.idx + 1))
	{
		FLog("ANIM: %s:%s selesai", g_acroAnim.lib, g_acroAnim.name);
		g_acroAnim.active = false;
		return NONE;
	}

	uint32_t v = (uint32_t)(g_acroAnim.idx + 1) & 0xFFFF;
	v |= (4u << 16);
	if (g_acroAnim.loop)   v |= (1u << 24);
	if (g_acroAnim.lockx)  v |= (1u << 25);
	if (g_acroAnim.locky)  v |= (1u << 26);
	if (g_acroAnim.freeze) v |= (1u << 27);
	v |= (1u << 28);
	return v;
}
'''
wr(p, s)

# server menghapus animasi pemain lokal -> hentikan juga pelacakan
p = S + '/net/scriptrpc.cpp'
s = rd(p)
s = patch(s, r'(if \(pPlayerPed\) \{\s+mat = pPlayerPed->m_pPed->GetMatrix\(\)\.ToRwMatrix\(\);)',
r"""{
			extern void AcroAnimClearLocal();
			if (playerId == pPlayerPool->GetLocalPlayerID()) AcroAnimClearLocal();
		}
		if (pPlayerPed) {
            mat = pPlayerPed->m_pPed->GetMatrix().ToRwMatrix();""", 'clear anim lokal')
wr(p, s)
p = S + '/net/localplayer.cpp'
s = rd(p)
s += r'''
void AcroAnimClearLocal()
{
	if (g_acroAnim.active) FLog("ANIM: dihapus oleh server (ClearAnimations)");
	g_acroAnim.active = false;
}
'''
wr(p, s)
print('OK  v4.29: sinkron animasi (kirim ke server, stop dengan Space/Jump)')


# ============================================================================================
# BAGIAN 58 (v4.29): kendaraan - perbaikan (/arepair) dan komponen (velg, NOS, dll) langsung terlihat.
#  - Penyebab body rusak tidak pulih: UpdateDamageStatus(0,0,0) hanya memanggil CAutomobile::Fix bila getter damage != 0,
#    padahal semua getter itu sudah di-stub (selalu 0) -> Fix tidak pernah jalan. Sekarang selalu Fix saat server kirim 0,0,0.
#    SetVehicleHealth >= 999 dari <999 juga memicu Fix.
#  - Komponen: event SCM "komponen kendaraan" (AddVehicleComponent) dan "paintjob" sebelumnya dikomentari -> baru muncul saat
#    kendaraan di-stream ulang (keluar/masuk interior, relog). Sekarang dipasang langsung di main thread.
# ============================================================================================
p = S + '/game/vehicle.cpp'
s = rd(p)
s = patch(s, r'if\(GetPanelDamageStatus\(\) \|\| GetDoorDamageStatus\(\) \|\| GetLightDamageStatus\(\)\)',
          'FLog("VEH: CAutomobile::Fix (server kirim damage 0,0,0)");\n\t\t\t\tif(true)', 'fix kendaraan selalu')
wr(p, s)

p = S + '/net/scriptrpc.cpp'
s = rd(p)
s = patch(s, r'pVehicle->SetHealth\(fHealth\);',
r"""float fOldHealth = pVehicle->m_pVehicle ? pVehicle->m_pVehicle->fHealth : 0.0f;
			pVehicle->SetHealth(fHealth);
			if (fHealth >= 999.0f && fOldHealth < 999.0f)
			{
				FLog("VEH: health %.0f -> %.0f (kendaraan %d) = perbaikan, panggil Fix", fOldHealth, fHealth, (int)VehicleID);
				pVehicle->UpdateDamageStatus(0, 0, 0);
			}""", 'health fix')
wr(p, s)

p = S + '/game/events.cpp'
s = rd(p)
s = patch(s, r'//\s*if\(CStreaming::TryLoadModel\(iComponent\)\)\s*//\s*ScriptCommand\(&add_car_component, iVehicleID, iComponent, &v\);',
r"""{
			VEHICLEID vidc = (VEHICLEID)dwParam1;
			int compc = iComponent;
			FLog("EVENT komponen: kendaraan %d komponen %d", (int)vidc, compc);
			if (compc >= 1000 && compc <= 1193)
			{
				CGame::PostToMainThread([vidc, compc]() {
					if (!pNetGame || !pNetGame->GetVehiclePool()) return;
					CVehicle* pv = pNetGame->GetVehiclePool()->GetAt(vidc);
					if (!pv) { FLog("EVENT komponen: kendaraan %d belum ada di client", (int)vidc); return; }
					try {
						pv->AddComponent(compc);
						FLog("EVENT komponen: %d terpasang di kendaraan %d", compc, (int)vidc);
					} catch (const std::exception& ex) {
						FLog("EVENT komponen: gagal pasang %d: %s", compc, ex.what());
					}
				});
			}
		}""", 'event komponen')
s = patch(s, r'//if \(iVehicleID\) ScriptCommand\(&change_car_skin, iVehicleID, dwParam2\);',
r"""{
			VEHICLEID vidp = (VEHICLEID)dwParam1;
			int paintp = iPaintJob;
			FLog("EVENT paintjob: kendaraan %d paintjob %d", (int)vidp, paintp);
			if (paintp >= 0 && paintp <= 2)
			{
				CGame::PostToMainThread([vidp, paintp]() {
					if (!pNetGame || !pNetGame->GetVehiclePool()) return;
					CVehicle* pv = pNetGame->GetVehiclePool()->GetAt(vidp);
					if (pv) pv->SetPaintJob((uint8_t)paintp);
				});
			}
		}""", 'event paintjob')
wr(p, s)
print('OK  v4.29: perbaikan kendaraan + komponen langsung')


# ============================================================================================
# BAGIAN 59 (v4.30): warna kendaraan ID 128-255 (mis. 211 ungu, 222 oren).
#  Penyebab: tabel warna bawaan libGTASA (CVehicleModelInfo::ms_vehicleColourTable) hanya 128 entri (0x200 byte),
#  tepat di belakangnya ada data lain -> indeks >= 128 membaca memori acak (hitam / glitch).
#  Perbaikan: semua pembaca tabel itu lewat satu slot GOT; slot dialihkan ke tabel 256 entri milik kita
#  (isi: 128 entri asli game + 128 entri SA-MP dari vehicleColoursTable.h).
# ============================================================================================
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'(void InstallHooks\(\)\s*\{)',
r"""static uint32_t g_acroVehColours[256];
#include "vehicleColoursTable.h"
static void AcroInstallColourTable()
{
	uintptr_t gotSlot = g_libGTASA + (VER_x32 ? 0x67764C : 0x84CCD8); // GOT: CVehicleModelInfo::ms_vehicleColourTable
	uintptr_t origAddr = *(uintptr_t*)gotSlot;
	for (int i = 0; i < 256; i++) g_acroVehColours[i] = VehicleColoursTableRGBA[i];
	// 128 entri pertama: pakai isi asli game bila sudah terisi (carcols.dat), kalau belum pakai tabel standar
	if (origAddr && origAddr != (uintptr_t)g_acroVehColours)
	{
		uint32_t* orig = (uint32_t*)origAddr;
		if (orig[1] != 0) for (int i = 0; i < 128; i++) g_acroVehColours[i] = orig[i];
	}
	CHook::Write(gotSlot, (uint32_t*)g_acroVehColours);
	FLog("WARNA: tabel warna kendaraan dialihkan ke 256 entri (asli=%p, baru=%p, warna[211]=%08X, warna[222]=%08X)",
		(void*)origAddr, (void*)g_acroVehColours, g_acroVehColours[211], g_acroVehColours[222]);
}

void InstallHooks()
{
	AcroInstallColourTable();""", 'tabel warna 256')
# guard pool null di jalur damage (spam tinju)
s = patch(s, r'return pNetGame->GetActorPool\(\)->FindIDFromGtaPtr\(pPed\);',
r"""if (pNetGame->GetActorPool()) return pNetGame->GetActorPool()->FindIDFromGtaPtr(pPed);""", 'guard actor pool')
s = patch(s, r'if \(pPlayerPool->GetAt\(PlayerID\)->IsNPC\(\)\)\s+return true;',
r"""{
				CRemotePlayer* pRP = pPlayerPool->GetAt(PlayerID);
				if (pRP && pRP->IsNPC()) return true;
			}""", 'guard npc')
s = patch(s, r'PlayerID == INVALID_PLAYER_ID \|\|\s+pPlayerPool->GetAt\(PlayerID\)->m_byteTeam != byteTeam',
r"""PlayerID == INVALID_PLAYER_ID || !pPlayerPool->GetAt(PlayerID) ||
		pPlayerPool->GetAt(PlayerID)->m_byteTeam != byteTeam""", 'guard team')
s = patch(s, r'(bool ComputeDamageResponse\(CPedDamageResponseCalculator\* calculator, CPedGTA\* pPed\)\s*\{)',
r"""bool ComputeDamageResponse(CPedDamageResponseCalculator* calculator, CPedGTA* pPed)
{
	{
		static uint32_t s_lastDmgLog = 0;
		uint32_t nowT = GetTickCount();
		if (nowT - s_lastDmgLog > 250 && calculator)
		{
			s_lastDmgLog = nowT;
			FLog("DMG: damager=%p ped=%p weapon=%d piece=%d factor=%.2f", (void*)calculator->m_pDamager, (void*)pPed,
				(int)calculator->m_weaponType, (int)calculator->m_pedPieceType, calculator->m_fDamageFactor);
		}
	}""", 'log damage')
wr(p, s)
print('OK  v4.30: warna kendaraan 128-255 + guard damage')


# ============================================================================================
# BAGIAN 60 (v4.30): handsup & jongkok terlihat dua arah, stop dengan Space/Jump.
#  Penyebab: (1) CPlayerPed::HasHandsUp() selalu false -> Android tidak pernah mengirim special action HANDSUP;
#  (2) CRemotePlayer::ProcessSpecialActions dan ProcessAnimation sudah dikomentari -> special action / "stop anim"
#  dari PC tidak pernah diterapkan di Android (PC jongkok / handsup tetap berdiri, stop pakai Space tidak berpengaruh).
#  Sekarang: handsup dilacak (flag), remote special action DUCK & HANDSUP diterapkan saat berubah (tepi), dan bila
#  PC mengirim "tanpa animasi" setelah animasi dari server, animasi di Android dihentikan. Semua dicatat di log.
# ============================================================================================
p = S + '/game/playerped.cpp'
s = rd(p)
s = patch(s, r'(int CPlayerPed::HasHandsUp\(\)\s*\{)',
r"""int CPlayerPed::HasHandsUp()
{
	extern bool AcroHandsUpActive(CPlayerPed* ped);
	return AcroHandsUpActive(this) ? 1 : 0;
}

int CPlayerPed::HasHandsUp_OLD()
{""", 'hasHandsUp')
s = patch(s, r'(ScriptCommand\(&task_hands_up, m_dwGTAId, -1\);)',
r"""ScriptCommand(&task_hands_up, m_dwGTAId, -1);
	{
		extern void AcroHandsUpStarted(CPlayerPed* ped);
		AcroHandsUpStarted(this);
	}""", 'handsUp start')
wr(p, s)

p = S + '/game/playerped.h'
s = rd(p)
s = patch(s, r'(\tint HasHandsUp\(\);)', "\tint HasHandsUp();\n\tint HasHandsUp_OLD();", 'hdr hasHandsUp')
wr(p, s)

p = S + '/net/localplayer.cpp'
s = rd(p)
s = patch(s, r'(m_pPlayerPed->iSpecialAction = byteSpecialAction;)',
r"""m_pPlayerPed->iSpecialAction = byteSpecialAction;
	{
		extern void AcroHandsUpSpecial(CPlayerPed* ped, uint8_t action);
		AcroHandsUpSpecial(m_pPlayerPed, byteSpecialAction);
	}""", 'handsup special')
# stop handsup dengan Space/Jump (di fungsi sync anim)
s = patch(s, r'(\t// format "tidak ada animasi" milik SA-MP: bit31 = 1)',
r"""	{
		extern void AcroHandsUpKeys(CPlayerPed* ped, uint16_t wKeys);
		AcroHandsUpKeys(ped, wKeys);
	}

	// format "tidak ada animasi" milik SA-MP: bit31 = 1""", 'handsup keys')
s += r'''

// ===================================================================== ACRO v4.30: handsup lokal
static bool g_acroHandsUp = false;
static uint32_t g_acroHandsUpTick = 0;

static bool AcroIsLocalPed(CPlayerPed* ped)
{
	if (!ped || !pNetGame || !pNetGame->GetPlayerPool() || !pNetGame->GetPlayerPool()->GetLocalPlayer()) return false;
	return pNetGame->GetPlayerPool()->GetLocalPlayer()->GetPlayerPed() == ped;
}

bool AcroHandsUpActive(CPlayerPed* ped)
{
	if (!g_acroHandsUp || !AcroIsLocalPed(ped)) return false;
	if (ped->IsInVehicle() || ped->IsDead())
	{
		FLog("HANDSUP: berhenti (di kendaraan / mati)");
		g_acroHandsUp = false;
		return false;
	}
	return true;
}

void AcroHandsUpStarted(CPlayerPed* ped)
{
	if (!AcroIsLocalPed(ped)) return;
	g_acroHandsUp = true;
	g_acroHandsUpTick = GetTickCount();
	FLog("HANDSUP: mulai (lokal) -> special action HANDSUP dikirim ke server");
}

void AcroHandsUpSpecial(CPlayerPed* ped, uint8_t action)
{
	if (action != SPECIAL_ACTION_HANDSUP && g_acroHandsUp && AcroIsLocalPed(ped))
	{
		FLog("HANDSUP: dihentikan server (special action %d)", (int)action);
		g_acroHandsUp = false;
		ped->ClearAllTasks();
	}
}

void AcroHandsUpKeys(CPlayerPed* ped, uint16_t wKeys)
{
	if (!g_acroHandsUp || !AcroIsLocalPed(ped)) return;
	if (GetTickCount() - g_acroHandsUpTick > 500 && (wKeys & (8 | 32)))
	{
		FLog("HANDSUP: dihentikan oleh tombol (keys=%d)", (int)wKeys);
		g_acroHandsUp = false;
		ped->ClearAllTasks();
	}
}
'''
wr(p, s)

# ---- remote: terapkan special action & stop anim
p = S + '/net/remoteplayer.cpp'
s = rd(p)
s = patch(s, r'//ProcessSpecialActions\(m_ofSync\.byteSpecialAction\);',
r"""{
				extern void AcroRemoteSpecial(CRemotePlayer* rp, uint8_t sa);
				AcroRemoteSpecial(this, m_ofSync.byteSpecialAction);
			}""", 'remote special')
s = patch(s, r'//ProcessAnimation\(\);',
r"""{
					extern void AcroRemoteAnimCheck(CRemotePlayer* rp, uint32_t dwAnim);
					AcroRemoteAnimCheck(this, m_ofSync.dwAnimation);
				}""", 'remote anim check')
s += r'''

// ===================================================================== ACRO v4.30: special action & stop-anim pemain remote
#include <unordered_map>
struct AcroRemState
{
	CPlayerPed* ped;
	int last;
	uint32_t lastApply;
	uint32_t noneSince;
};
static std::unordered_map<CRemotePlayer*, AcroRemState> g_acroRemState;

static AcroRemState& AcroRemGet(CRemotePlayer* rp, CPlayerPed* ped)
{
	AcroRemState& st = g_acroRemState[rp];
	if (st.ped != ped)
	{
		st.ped = ped;
		st.last = 0;
		st.lastApply = 0;
		st.noneSince = 0;
	}
	return st;
}

void AcroRemoteSpecial(CRemotePlayer* rp, uint8_t sa)
{
	if (!rp) return;
	CPlayerPed* ped = rp->GetPlayerPed();
	if (!ped || !ped->m_pPed || !ped->m_pPed->IsAdded() || ped->IsInVehicle()) return;

	AcroRemState& st = AcroRemGet(rp, ped);
	uint32_t now = GetTickCount();

	if (st.last != (int)sa)
	{
		FLog("SPECIAL: pemain %d special action %d -> %d", (int)rp->GetID(), st.last, (int)sa);
		if (st.last == SPECIAL_ACTION_DUCK && sa != SPECIAL_ACTION_DUCK) ped->ResetCrouch();
		if (st.last == SPECIAL_ACTION_HANDSUP && sa != SPECIAL_ACTION_HANDSUP) ped->ClearAllTasks();
		if (sa == SPECIAL_ACTION_DUCK) { ped->ApplyCrouch(); st.lastApply = now; }
		if (sa == SPECIAL_ACTION_HANDSUP) { ped->HandsUp(); st.lastApply = now; }
		st.last = (int)sa;
		return;
	}

	// pertahankan pose (task bisa terputus oleh sync tombol dari PC)
	if (now - st.lastApply > 400)
	{
		if (sa == SPECIAL_ACTION_DUCK && !ped->IsCrouching())
		{
			FLog("SPECIAL: pemain %d jongkok diterapkan ulang", (int)rp->GetID());
			ped->ApplyCrouch();
			st.lastApply = now;
		}
		else if (sa == SPECIAL_ACTION_HANDSUP && !ped->IsAnimationPlaying((char*)"handsup"))
		{
			FLog("SPECIAL: pemain %d handsup diterapkan ulang", (int)rp->GetID());
			ped->HandsUp();
			st.lastApply = now;
		}
	}
}

// dipanggil dari AcroAnimTrack untuk ped remote (animasi dipasang server)
static std::unordered_map<CPlayerPed*, uint32_t> g_acroRemAnimStart;
void AcroRemoteAnimStarted(CPlayerPed* ped)
{
	if (ped) g_acroRemAnimStart[ped] = GetTickCount();
}

void AcroRemoteAnimCheck(CRemotePlayer* rp, uint32_t dwAnim)
{
	if (!rp) return;
	CPlayerPed* ped = rp->GetPlayerPed();
	if (!ped || !ped->m_pPed || !ped->m_pPed->IsAdded()) return;
	auto it = g_acroRemAnimStart.find(ped);
	if (it == g_acroRemAnimStart.end()) return;

	AcroRemState& st = AcroRemGet(rp, ped);
	uint32_t now = GetTickCount();
	uint32_t dw = dwAnim;
	bool none = (dw >> 31) != 0; // hanya klien PC/Android baru mengirim bit31; klien lama mengirim 0 -> diabaikan

	if (!none) { st.noneSince = 0; return; }
	if (st.noneSince == 0) { st.noneSince = now; return; }
	if (now - st.noneSince > 500 && now - it->second > 800)
	{
		FLog("ANIM: pemain %d: PC mengirim 'tanpa animasi' -> animasi dihentikan", (int)rp->GetID());
		ped->PlayAnimationFromIndex(0, 4.0f);
		g_acroRemAnimStart.erase(it);
		st.noneSince = 0;
	}
}
'''
wr(p, s)

# ApplyAnimation untuk pemain remote ikut dicatat
p = S + '/net/localplayer.cpp'
s = rd(p)
s = patch(s, r'(\tif \(pNetGame->GetPlayerPool\(\)->GetLocalPlayer\(\)->GetPlayerPed\(\) != ped\) return;\n)',
r"""	if (pNetGame->GetPlayerPool()->GetLocalPlayer()->GetPlayerPed() != ped)
	{
		extern void AcroRemoteAnimStarted(CPlayerPed* ped);
		AcroRemoteAnimStarted(ped);
		return;
	}
""", 'catat anim remote')
wr(p, s)
print('OK  v4.30: handsup/jongkok dua arah + stop anim remote')


# ============================================================================================
# BAGIAN 61 (v4.30): tab list - angka sampah & warna salah pada pembukaan pertama.
#  Penyebab: m_iPlayerScores/m_dwPlayerPings tidak pernah diinisialisasi, dan data skor/ping baru datang lewat RPC
#  setelah daftar sudah digambar. Sekarang diinisialisasi 0 dan daftar dibangun ulang begitu RPC skor/ping tiba.
# ============================================================================================
p = S + '/net/playerpool.cpp'
s = rd(p)
s = patch(s, r'(m_pLocalPlayer = new CLocalPlayer\(\);)',
r"""m_pLocalPlayer = new CLocalPlayer();
	memset(m_iPlayerScores, 0, sizeof(m_iPlayerScores));
	memset(m_dwPlayerPings, 0, sizeof(m_dwPlayerPings));
	memset(m_szPlayerNames, 0, sizeof(m_szPlayerNames));""", 'init skor/ping')
wr(p, s)

p = S + '/net/netrpc.cpp'
s = rd(p)
s = patch(s, r'(pPlayerPool->UpdatePlayerPing\(playerId, iPlayerPing\);\s*\})',
r"""pPlayerPool->UpdatePlayerPing(playerId, iPlayerPing);
	}
	{
		extern volatile uint32_t g_acroScoreRev;
		g_acroScoreRev++;
	}""", 'rev skor')
wr(p, s)

p = S + '/gui/samp_widgets/playertablist.cpp'
s = rd(p)
s = patch(s, r'(extern CNetGame\* pNetGame;)',
r"""extern CNetGame* pNetGame;
volatile uint32_t g_acroScoreRev = 0;
static uint32_t g_acroScoreSeen = 0;""", 'rev var')
s = patch(s, r'(\tpNetGame->UpdatePlayerScoresAndPings\(\);\n)',
"\tpNetGame->UpdatePlayerScoresAndPings();\n\tg_acroScoreSeen = g_acroScoreRev;\n", 'rev seen')
s = patch(s, r'(\t\t\tdata <<\n\t\t\t\t/\* playerid \*/\n\t\t\t\tremoteColorTag)',
r"""FLog("TAB: id=%d nama=%s warna=%s skor=%d ping=%d", i, pPlayerPool->GetPlayerName(i), remoteColorTag.c_str(),
				pPlayerPool->GetPlayerScore(i), pPlayerPool->GetPlayerPing(i));

			data <<
				/* playerid */
				remoteColorTag""", 'log tab')
s = patch(s, r'(void PlayerTabList::draw\(ImGuiRenderer\* renderer\)\s*\{)',
r"""void PlayerTabList::draw(ImGuiRenderer* renderer)
{
	if (g_acroScoreSeen != g_acroScoreRev && m_tabList != nullptr && pNetGame)
	{
		// skor/ping baru tiba dari server -> bangun ulang daftar
		g_acroScoreSeen = g_acroScoreRev;
		FLog("TAB: skor/ping baru dari server, daftar dibangun ulang");
		this->removeChild(m_tabList);
		m_tabList = new TabListWidget();
		this->addChild(m_tabList);
		this->assemble();
		this->performLayout();
	}""", 'rebuild tab')
wr(p, s)
print('OK  v4.30: tab list')


# ============================================================================================
# BAGIAN 62 (v4.30): bar darah/armor di atas kepala pemain yang diam di motor ikut bergetar/"scrolling".
#  Perbaikan: posisi tulang kepala diberi zona mati (jitter kecil diabaikan) dan status armor (bar tambahan yang menggeser
#  bar darah) harus stabil 400 ms sebelum berubah. Perubahan darah/armor dicatat di log ("TAG: ...").
# ============================================================================================
p = S + '/playertags.cpp'
s = rd(p)
s = patch(s, r'(void CPlayerTags::Render\(ImGuiRenderer\* renderer\)\s*\{)',
r"""struct AcroTagState
{
	bool hasPos;
	float px, py, pz;
	bool armourShown;
	uint32_t armourSince;
	float lastHealth, lastArmour;
};
static AcroTagState g_acroTag[MAX_PLAYERS];

static float AcroStableArmour(PLAYERID id, float health, float armour)
{
	if (id >= MAX_PLAYERS) return armour;
	AcroTagState& t = g_acroTag[id];
	uint32_t now = GetTickCount();
	if (t.lastHealth != health || t.lastArmour != armour)
	{
		FLog("TAG: pemain %d darah=%.1f armor=%.1f", (int)id, health, armour);
		t.lastHealth = health;
		t.lastArmour = armour;
	}
	bool want = armour > 0.0f;
	if (want == t.armourShown) t.armourSince = 0;
	else if (t.armourSince == 0) t.armourSince = now;
	else if (now - t.armourSince > 400) { t.armourShown = want; t.armourSince = 0; }
	if (!t.armourShown) return 0.0f;
	return armour > 1.0f ? armour : 1.0f;
}

void CPlayerTags::Render(ImGuiRenderer* renderer)
{""", 'tag helper')
s = patch(s, r'(\t\t\t\t\t\t\tpPlayerPed->GetBonePosition\(8, &vecPos\);)',
r"""pPlayerPed->GetBonePosition(8, &vecPos);
							{
								AcroTagState& t = g_acroTag[playerId];
								float dx = vecPos.x - t.px, dy = vecPos.y - t.py, dz = vecPos.z - t.pz;
								if (t.hasPos && (dx * dx + dy * dy + dz * dz) < 0.0225f)
								{
									vecPos.x = t.px; vecPos.y = t.py; vecPos.z = t.pz; // jitter kecil diabaikan
								}
								else
								{
									t.hasPos = true; t.px = vecPos.x; t.py = vecPos.y; t.pz = vecPos.z;
								}
							}""", 'deadband tag')
s = patch(s, r'pRemotePlayer->m_fReportedArmour,',
          'AcroStableArmour(playerId, pRemotePlayer->m_fReportedHealth, pRemotePlayer->m_fReportedArmour),', 'armor stabil')
wr(p, s)
print('OK  v4.30: nametag stabil')


# ============================================================================================
# BAGIAN 63 (v4.31): FREEZE ~275 ms tiap 5 detik = diagnostik buatan sendiri.
#  Bukti dari samp_log v4.30: 360 baris "PATAH" (250-300 ms) untuk 393 blok PROFIL -> tepat 1 per 5 detik.
#  Penyebab: tiap 5 detik thread render membaca puluhan file sysfs termal/frekuensi (lambat di Qualcomm) + sampler
#  SIGPROF 8 ms + dladdr ribuan sampel. Semuanya dimatikan; bisa dinyalakan lagi dengan membuat file
#  Android/data/com.samp.mobile/files/diag.txt .
# ============================================================================================
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'if \(!s_acroSampOn\) \{ s_acroSampOn = true; acroSampStart\(\); \}',
          'if (!s_acroSampOn) { s_acroSampOn = true; if (access("/storage/emulated/0/Android/data/com.samp.mobile/files/diag.txt", F_OK) == 0) acroSampStart(); }', 'sampler off')
s = patch_keep(s, r'\n(\s+)acroSampReport\(\);',
          lambda m: '\n' + m.group(1) + 'if (access("/storage/emulated/0/Android/data/com.samp.mobile/files/diag.txt", F_OK) == 0) acroSampReport();', 'sampler report off')
s = patch_keep(s, r'\{\n(\s+)static double acroCpuPrev = 0, acroWallPrev = 0;',
          lambda m: 'if (access("/storage/emulated/0/Android/data/com.samp.mobile/files/diag.txt", F_OK) == 0) {\n' + m.group(1) + 'static double acroCpuPrev = 0, acroWallPrev = 0;', 'termal off')
if '#include <unistd.h>\n#include <errno.h>' not in s:
    s = '#include <unistd.h>\n' + s
wr(p, s)
print('OK  v4.31: diagnostik periodik (sysfs termal + sampler) dimatikan -> freeze 275 ms/5 dtk hilang')


# ============================================================================================
# BAGIAN 64 (v4.31): health/armor pemain & kendaraan remote loncat acak (log: darah 100,0,100,0,... / 56,49,0,21,...).
#  Akibatnya bar darah di atas kepala "scrolling" dan kendaraan pemain PC tiba-tiba kena health 0 -> terbakar
#  -> meledak -> hilang di Android (PC normal). Akar masalah paket belum pasti -> filter: nilai baru harus muncul
#  3 paket berturut-turut sebelum dipakai; health kendaraan turun ke <250 juga harus 3 paket berturut-turut.
#  Paket mentah dicatat ("SYNC onfoot/incar ...") tiap 1,5 dtk agar bisa dianalisa.
# ============================================================================================
p = S + '/net/remoteplayer.cpp'
s = rd(p)
s = patch(s, r'(void CRemotePlayer::Process\(\)\n\{)',
r"""struct AcroHpDeb { float shown; float cand; int cnt; bool init; };
static std::unordered_map<const void*, AcroHpDeb> g_acroHpDeb;
static float AcroDebounce(const void* key, float v, int need)
{
	AcroHpDeb& d = g_acroHpDeb[key];
	if (!d.init) { d.init = true; d.shown = v; d.cand = v; d.cnt = 0; return v; }
	if (v == d.shown) { d.cnt = 0; d.cand = v; return d.shown; }
	if (v == d.cand) d.cnt++; else { d.cand = v; d.cnt = 1; }
	if (d.cnt >= need) { d.shown = v; d.cnt = 0; }
	return d.shown;
}
static std::unordered_map<const void*, int> g_acroVehLow;
static float AcroVehHp(const void* veh, float v)
{
	int& low = g_acroVehLow[veh];
	AcroHpDeb& d = g_acroHpDeb[veh];
	if (!d.init) { d.init = true; d.shown = v; }
	if (v < 250.0f && d.shown >= 250.0f)
	{
		if (++low < 3) { FLog("VEH: health sync %.0f diabaikan (sebelumnya %.0f, %d/3)", v, d.shown, low); return d.shown; }
	}
	else low = 0;
	d.shown = v;
	return v;
}

void CRemotePlayer::Process()
{""", 'helper debounce')
s = patch(s, r'm_fReportedHealth = ofSync->byteHealth;\s*m_fReportedArmour = ofSync->byteArmour;',
r"""m_fReportedHealth = AcroDebounce((const char*)this + 1, (float)ofSync->byteHealth, 3);
		m_fReportedArmour = AcroDebounce((const char*)this + 2, (float)ofSync->byteArmour, 3);""", 'deb onfoot')
s = patch(s, r'm_fReportedHealth = picSync->bytePlayerHealth;\s*m_fReportedArmour = picSync->bytePlayerArmour;',
r"""m_fReportedHealth = AcroDebounce((const char*)this + 1, (float)picSync->bytePlayerHealth, 3);
		m_fReportedArmour = AcroDebounce((const char*)this + 2, (float)picSync->bytePlayerArmour, 3);""", 'deb incar')
s = patch(s, r'm_pCurrentVehicle->SetHealth\(acH\);', 'm_pCurrentVehicle->SetHealth(AcroVehHp(m_pCurrentVehicle, acH));', 'deb incar veh', count=2)
s = patch(s, r'm_fReportedHealth = psSync->bytePlayerHealth;\s*m_fReportedArmour = psSync->bytePlayerArmour;',
r"""m_fReportedHealth = AcroDebounce((const char*)this + 1, (float)psSync->bytePlayerHealth, 3);
	m_fReportedArmour = AcroDebounce((const char*)this + 2, (float)psSync->bytePlayerArmour, 3);""", 'deb passenger')
if '#include <unordered_map>' not in s.split('CRemotePlayer::Process')[0]:
    s = s.replace('#include "../vendor/encoding/encoding.h"', '#include "../vendor/encoding/encoding.h"\n#include <unordered_map>', 1)
wr(p, s)

p = S + '/net/netgame.cpp'
s = rd(p)
s = patch(s, r'(\tif \(pRemotePlayer\) \{\n\t\tpRemotePlayer->StoreOnFootFullSyncData\(&ofSync, 0\);)',
r"""	{
		static uint32_t s_lastOf = 0; uint32_t nowT = GetTickCount();
		if (nowT - s_lastOf > 1500)
		{
			s_lastOf = nowT;
			FLog("SYNC onfoot id=%d len=%d hp=%d arm=%d senjata=%d special=%d anim=%08X kec=%.2f,%.2f,%.2f", (int)playerId, (int)pkt->length,
				(int)ofSync.byteHealth, (int)ofSync.byteArmour, (int)ofSync.byteCurrentWeapon, (int)ofSync.byteSpecialAction,
				(unsigned)ofSync.dwAnimation, ofSync.vecMoveSpeed.x, ofSync.vecMoveSpeed.y, ofSync.vecMoveSpeed.z);
		}
	}
	if (pRemotePlayer) {
		pRemotePlayer->StoreOnFootFullSyncData(&ofSync, 0);""", 'log sync onfoot')
s = patch(s, r'(\tif \(pRemotePlayer\) \{\n\t\tpRemotePlayer->StoreInCarFullSyncData\(&icSync, 0\);)',
r"""	{
		static uint32_t s_lastIc = 0; uint32_t nowT = GetTickCount();
		if (nowT - s_lastIc > 1500)
		{
			s_lastIc = nowT;
			FLog("SYNC incar id=%d len=%d kendaraan=%d hpKend=%.0f hp=%d arm=%d senjata=%d kec=%.2f,%.2f,%.2f", (int)PlayerID, (int)pkt->length,
				(int)icSync.VehicleID, icSync.fCarHealth, (int)icSync.bytePlayerHealth, (int)icSync.bytePlayerArmour,
				(int)icSync.byteCurrentWeapon, icSync.vecMoveSpeed.x, icSync.vecMoveSpeed.y, icSync.vecMoveSpeed.z);
		}
	}
	if (pRemotePlayer) {
		pRemotePlayer->StoreInCarFullSyncData(&icSync, 0);""", 'log sync incar')
wr(p, s)

p = S + '/playertags.cpp'
s = rd(p)
s = patch(s, r'FLog\("TAG: pemain %d darah=%\.1f armor=%\.1f", \(int\)id, health, armour\);',
r"""{ static uint32_t s_lastTag[MAX_PLAYERS]; if (now - s_lastTag[id] > 1000) { s_lastTag[id] = now; FLog("TAG: pemain %d darah=%.1f armor=%.1f", (int)id, health, armour); } }""", 'tag log rate')
wr(p, s)
print('OK  v4.31: filter health acak + log sync mentah')


# ============================================================================================
# BAGIAN 65 (v4.31): AKAR MASALAH health acak / kendaraan terbakar sendiri / bar darah "scrolling" (hanya saat diam).
#  Log: "HP kendaraan pemain 0 di luar batas: 22278.0" 397 kali, health pemain loncat 0/100/56/49/... saat kendaraan DIAM.
#  RakNet SA-MP: WriteVector menulis 3 short HANYA bila magnitude > 0.00001. Kendaraan diam punya kecepatan sangat kecil
#  (non-nol tapi <= 0.00001): pengirim tidak menulis short, tapi pembaca client ini memakai "!= 0" sehingga membaca
#  48 bit ekstra -> seluruh sisa paket (health kendaraan, health/armor, senjata, dll) bergeser dan jadi sampah.
#  Perbaikan: ReadVector dan WriteVector memakai ambang 0.00001 seperti SA-MP.
# ============================================================================================
p = S + '/vendor/raknet/BitStream_NoTemplate.cpp'
s = rd(p)
s = patch(s, r'if \(magnitude!=0\.0f\)', 'if (magnitude > 0.00001f)', 'ReadVector ambang')
s = patch(s, r'if \(magnitude > 0\.0f\)', 'if (magnitude > 0.00001f)', 'WriteVector ambang')
wr(p, s)
p = S + '/vendor/raknet/BitStream.h'
s = rd(p)
s = patch(s, r'if \(magnitude!=0\.0\)', 'if (magnitude > 0.00001f)', 'ReadVector tmpl')
s = patch(s, r'if \(magnitude > 0\.0\)', 'if (magnitude > 0.00001f)', 'WriteVector tmpl')
wr(p, s)
print('OK  v4.31: ReadVector/WriteVector ambang 0.00001 (akar masalah sync kendaraan diam)')


# ============================================================================================
# BAGIAN 66 (v4.31): damage PC -> Android, lampu, mesin (server tanpa manual engine/lights)
#  a) remoteplayer.cpp StoreBulletFullSyncData mengambil ALAMAT pointer (&m_pPed / &m_pVehicle) bukan pointer-nya
#     -> entity sampah di hook ProcessLineOfSight -> peluru remote tidak kena ped lokal. Hapus '&'.
#  b) ApplyLightState/ApplyEngineState menulis int mentah (-1/255 jadi 1) -> lampu selalu menyala (lampu rem/belakang
#     nyala terus). Dijepit ke 0/1 (hanya 1 = nyala).
#  c) Server non-manual: mesin ON bila kendaraan punya pengemudi (lokal ATAU remote), OFF bila kosong.
#  d) Kendaraan tanpa pengemudi: pedal rem di-nol-kan supaya lampu rem tidak menempel.
# ============================================================================================
p = S + '/net/remoteplayer.cpp'
s = rd(p)
s = patch(s, r'reinterpret_cast<CEntityGTA \*>\(&pGame->FindPlayerPed\(\)->m_pPed\)',
          'reinterpret_cast<CEntityGTA *>(pGame->FindPlayerPed()->m_pPed)', 'bullet ent lokal')
s = patch(s, r'reinterpret_cast<CEntityGTA \*>\(&pPlayerPed->m_pPed\)',
          'reinterpret_cast<CEntityGTA *>(pPlayerPed->m_pPed)', 'bullet ent ped')
s = patch(s, r'reinterpret_cast<CEntityGTA \*>\(&pVehiclePool->GetAt\(\s*btSync->PlayerID\)->m_pVehicle\)',
          'reinterpret_cast<CEntityGTA *>(pVehiclePool->GetAt(btSync->PlayerID)->m_pVehicle)', 'bullet ent veh')
wr(p, s)

p = S + '/game/vehicle.cpp'
s = rd(p)
s = patch(s, r'm_pVehicle->m_nVehicleFlags\.bEngineOn = iState;',
          'm_pVehicle->m_nVehicleFlags.bEngineOn = (iState == 1) ? 1 : 0;', 'engine clamp')
s = patch(s, r'm_pVehicle->m_nVehicleFlags\.bLightsOn = iState;',
          'm_pVehicle->m_nVehicleFlags.bLightsOn = (iState == 1) ? 1 : 0;', 'lights clamp')
wr(p, s)

p = S + '/net/vehiclepool.cpp'
s = rd(p)
s = patch(s, r'if \(pVehicle->GetEngineState\(\) == -1\) \{\s*if \(!pVehicle->IsDriverLocalPlayer\(\)\)\s*pVehicle->ApplyEngineState\(0\);\s*else\s*pVehicle->ApplyEngineState\(1\);\s*\} else if \(pVehicle->GetEngineState\(\) != -1\) \{\s*pVehicle->ApplyEngineState\(pVehicle->GetEngineState\(\)\);\s*\}',
r'''{
                                // v4.31: server non-manual -> mesin ON jika ada pengemudi (lokal/remote)
                                bool acHasDrv = pVehicle->m_pVehicle && pVehicle->m_pVehicle->pDriver != nullptr;
                                pVehicle->ApplyEngineState(acHasDrv ? 1 : 0);
                                if (!acHasDrv && pVehicle->m_pVehicle)
                                    pVehicle->m_pVehicle->m_fBreakPedal = 0.0f;
                            }''', 'engine non-manual')
wr(p, s)
print('OK  v4.31: damage PC->Android (pointer entity), lampu & mesin non-manual')


# ============================================================================================
# BAGIAN 67 (v4.31): (a) damage senjata PC -> Android dikirim ke server dengan nilai standar SA-MP
#  Log: TAKE untuk senjata 29/30 terkirim tetapi faktor=8.00 (x0.33 = 2.64) padahal standar SA-MP AK/M4 = 30 (x0.33 = 9.9).
#  Server RP yang memvalidasi/menghitung dari 'amount' menolak/mengabaikan nilai kecil -> darah tidak berkurang.
#  (b) lampu rem menempel: untuk kendaraan yang disupir pemain remote, pedal rem/handbrake mengikuti tombol PC
#      (KEY_JUMP = rem, KEY_HANDBRAKE = rem tangan); kalau tidak ditekan -> 0.
# ============================================================================================
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'(?=bool ComputeDamageResponse\(CPedDamageResponseCalculator\* calculator, CPedGTA\* pPed\))',
r'''// v4.31: nilai damage senjata api standar SA-MP (weapon.dat; dikali 0.33 saat dikirim)
static float AcroGunFactor(int w, float def)
{
	switch (w) {
		case 22: return 25.0f;  case 23: return 40.0f;  case 24: return 140.0f;
		case 25: return 10.0f;  case 26: return 10.0f;  case 27: return 10.0f;
		case 28: return 20.0f;  case 29: return 25.0f;  case 30: return 30.0f;
		case 31: return 30.0f;  case 32: return 20.0f;  case 33: return 75.0f;
		case 34: return 125.0f;
	}
	return def;
}
''', 'AcroGunFactor')
s = patch(s, r'pLocalPlayer->SendTakeDamageEvent\(PlayerID,\s*calculator->m_fDamageFactor,',
          'pLocalPlayer->SendTakeDamageEvent(PlayerID, AcroGunFactor((int)calculator->m_weaponType, calculator->m_fDamageFactor),', 'TAKE faktor standar')
wr(p, s)

p = S + '/net/vehiclepool.cpp'
s = rd(p)
s = patch(s, r'(?=if \(pVehicle->m_pVehicle != m_pGTAVehicles\[VehicleID\]\))',
r'''// v4.31: rem/lampu rem untuk kendaraan yang disupir pemain remote mengikuti tombol PC
                        if (pVehicle->m_pVehicle && pVehicle->m_pVehicle->pDriver &&
                            pVehicle->m_pVehicle->pDriver != GamePool_FindPlayerPed())
                        {
                            PLAYERID acDrvId = FindPlayerIDFromGtaPtr((CEntityGTA*)pVehicle->m_pVehicle->pDriver);
                            CRemotePlayer* acRp = (acDrvId != INVALID_PLAYER_ID) ? pNetGame->GetPlayerPool()->GetAt(acDrvId) : nullptr;
                            if (acRp && acRp->GetPlayerPed())
                            {
                                uint8_t acNum = acRp->GetPlayerPed()->m_bytePlayerNumber;
                                if (acNum < PLAYER_PED_SLOTS)
                                {
                                    pVehicle->m_pVehicle->m_fBreakPedal = RemotePlayerKeys[acNum].bKeys[KEY_JUMP] ? 1.0f : 0.0f;
                                    if (!RemotePlayerKeys[acNum].bKeys[KEY_HANDBRAKE])
                                        pVehicle->m_pVehicle->m_nVehicleFlags.bIsHandbrakeOn = 0;
                                }
                            }
                        }

                        ''', 'rem remote')
s = patch(s, r'(?=void CVehiclePool::Process\(\))',
          'extern PLAYERID FindPlayerIDFromGtaPtr(CEntityGTA* pEntity);\n', 'extern FindPlayerID')
wr(p, s)
print('OK  v4.31: faktor damage senjata standar + rem remote')


# ============================================================================================
# BAGIAN 68 (v4.32): lampu rem remote + log diagnostik tembakan masuk
#  a) pad.cpp AllVehicles__ProcessControl_hook: SETELAH ProcessControl asli (dan sebelum PreRender), untuk kendaraan
#     yang disupir pemain remote paksa m_fBreakPedal/m_fGasPedal sesuai tombol PC (rem tidak menempel).
#     Log 'LAMPU:' tiap 2 dtk berisi tombol, pedal dan flag lampu -> bukti untuk build berikutnya.
#  b) netgame.cpp Packet_BulletSync: log 'BULLET:' (rate limit) -> membuktikan apakah tembakan PC sampai ke client.
# ============================================================================================
p = S + '/game/pad.cpp'
s = rd(p)
s = patch(s, r'\(\( void \(\*\)\(CVehicleGTA\*\)\)\(g_libGTASA \+ call_addr \+ \(VER_x32 \? 1 : 0\)\)\)\(pVehicle\);\s*if \(acRemote\) CWorld::PlayerInFocus = acOldFocus;',
r'''(( void (*)(CVehicleGTA*))(g_libGTASA + call_addr + (VER_x32 ? 1 : 0)))(pVehicle);

        if (acRemote)
        {
            bool acBrake = RemotePlayerKeys[acDrv].bKeys[ePadKeys::KEY_JUMP];
            bool acGas = RemotePlayerKeys[acDrv].bKeys[ePadKeys::KEY_SPRINT];
            pVehicle->m_fBreakPedal = acBrake ? 1.0f : 0.0f;
            if (!acGas && !acBrake) pVehicle->m_fGasPedal = 0.0f;
            static uint32_t s_acLampLog = 0;
            uint32_t acNow = GetTickCount();
            if (acNow - s_acLampLog > 2000)
            {
                s_acLampLog = acNow;
                extern void FLog(const char* fmt, ...);
                FLog("LAMPU: pengemudi=%d gas=%d rem=%d rtangan=%d | pedalGas=%.2f pedalRem=%.2f lampu=%d mesin=%d rtanganFlag=%d",
                     (int)acDrv, (int)acGas, (int)acBrake, (int)RemotePlayerKeys[acDrv].bKeys[ePadKeys::KEY_HANDBRAKE],
                     pVehicle->m_fGasPedal, pVehicle->m_fBreakPedal, (int)pVehicle->m_nVehicleFlags.bLightsOn,
                     (int)pVehicle->m_nVehicleFlags.bEngineOn, (int)pVehicle->m_nVehicleFlags.bIsHandbrakeOn);
            }
        }

        if (acRemote) CWorld::PlayerInFocus = acOldFocus;''', 'pedal setelah ProcessControl')
wr(p, s)

p = S + '/net/netgame.cpp'
s = rd(p)
s = patch(s, r'(bsData\.Read\(\(char\*\)&btSync, sizeof\(BULLET_SYNC_DATA\)\);)',
r'''bsData.Read((char*)&btSync, sizeof(BULLET_SYNC_DATA));
	{
		extern int g_iLagCompensationMode;
		static uint32_t s_lastBl = 0; uint32_t nowBl = GetTickCount();
		if (nowBl - s_lastBl > 300)
		{
			s_lastBl = nowBl;
			FLog("BULLET: dari=%d senjata=%d tipeHit=%d target=%d modeLag=%d", (int)PlayerID, (int)btSync.byteWeaponID,
				(int)btSync.byteHitType, (int)btSync.PlayerID, g_iLagCompensationMode);
		}
	}''', 'log bullet')
wr(p, s)
print('OK  v4.32: pedal rem remote setelah ProcessControl + log LAMPU/BULLET')


# ============================================================================================
# BAGIAN 69 (v4.32): simbol Webdings jadi huruf biasa + ikon textdraw jadi gembok semua + crash saat turun mobil
#  a) scriptrpc.cpp (RPC material objek jenis 2): nama font dibaca tanpa '\0' penutup -> log 'Webdings7???',
#     'Wingdings,?', 'Arialngs' -> font simbol tak dikenali -> tampil 'a','b','n'. Beri penutup.
#  b) textdraw.cpp LoadFromTxdSlot: 'RwTexture* tex;' TIDAK diinisialisasi -> untuk slot texdb (samp, mobile, ...)
#     mengembalikan pointer sampah = tekstur acak (semua jadi gembok) dan ~CTextDraw memanggil RwTextureDestroy pada
#     pointer sampah (kandidat crash saat textdraw/kendaraan dilepas).
# ============================================================================================
p = S + '/net/scriptrpc.cpp'
s = rd(p)
s = patch(s, r'bsData\.Read\(fontname, byteLength\);', 'bsData.Read(fontname, byteLength);\n\t\tfontname[byteLength] = \'\\0\';', 'fontname terminator')
wr(p, s)
p = S + '/game/textdraw.cpp'
s = rd(p)
s = patch(s, r'RwTexture\* tex;\s*if \(strncmp\(szSlot, "none", 5u\)\)', 'RwTexture* tex = nullptr;\n    if (strncmp(szSlot, "none", 5u))', 'tex init')
wr(p, s)
print('OK  v4.32: font name terminator + RwTexture* tex = nullptr')

# ============================================================================================
# BAGIAN 70 (v4.33): crash SIGSEGV di CObjectPool::LookupGtaPtr (render) saat login server dgn ~1000 objek
# ============================================================================================
#  - ID objek dari server tidak dicek batas (>=1000 menulis di luar array), GetAt off-by-one
#  - map menyimpan pointer CObject mentah -> bisa dangling; sekarang simpan index & divalidasi
p = S + '/net/objectpool.h'
s = rd(p)
s = patch(s, r'std::unordered_map<const void\*, CObject\*> m_GtaMap;', 'std::unordered_map<const void*, unsigned short> m_GtaMap;', 'objpool map idx')
s = patch(s, r'if \(ObjectID <= MAX_OBJECTS && m_bObjectSlotState\[ObjectID\]\)', 'if (ObjectID < MAX_OBJECTS && m_bObjectSlotState[ObjectID])', 'objpool GetAt batas')
wr(p, s)

p = S + '/net/objectpool.cpp'
s = rd(p)
s = patch(s, r'bool CObjectPool::New\(OBJECTID ObjectID, int iModel, CVector vecPos, CVector vecRot, float fDrawDistance\)\s*\{\s*m_bMapDirty = true;',
 'bool CObjectPool::New(OBJECTID ObjectID, int iModel, CVector vecPos, CVector vecRot, float fDrawDistance)\n{\n\tif (ObjectID >= MAX_OBJECTS) return false;\n\tm_bMapDirty = true;', 'objpool New batas')
s = patch(s, r'	m_pObjects\[ObjectID\] = pGame->NewObject\(iModel, vecPos, vecRot, fDrawDistance\);\s*if \(!m_pObjects\[ObjectID\]\) return false;',
 '	m_pObjects[ObjectID] = pGame->NewObject(iModel, vecPos, vecRot, fDrawDistance);\n\tif (!m_pObjects[ObjectID]) { m_bObjectSlotState[ObjectID] = false; return false; }', 'objpool New gagal')
s = patch(s, r'CObject\* CObjectPool::LookupGtaPtr\(const void\* p\)\s*\{.*?\n\}\n',
'''CObject* CObjectPool::LookupGtaPtr(const void* p)
{
	if (!p) return nullptr;
	if (m_bMapDirty)
	{
		m_GtaMap.clear();
		for (OBJECTID i = 0; i < MAX_OBJECTS; i++)
			if (m_bObjectSlotState[i] && m_pObjects[i] && m_pObjects[i]->m_pEntity)
				m_GtaMap[(const void*)m_pObjects[i]->m_pEntity] = (unsigned short)i;
		m_bMapDirty = false;
	}
	auto it = m_GtaMap.find(p);
	if (it == m_GtaMap.end()) return nullptr;
	unsigned short idx = it->second;
	if (idx >= MAX_OBJECTS || !m_bObjectSlotState[idx] || !m_pObjects[idx] ||
		(const void*)m_pObjects[idx]->m_pEntity != p)
	{
		m_bMapDirty = true; // entri basi, bangun ulang di panggilan berikut
		return nullptr;
	}
	return m_pObjects[idx];
}
''', 'objpool Lookup aman')
wr(p, s)
print('OK  v4.33: objectpool batas ID + lookup tervalidasi')

# ============================================================================================
# BAGIAN 71 (v4.33): hex dump RPC yang belum dikenal (cari cara server UIF kirim audio stream)
# ============================================================================================
p = S + '/vendor/raknet/RakPeer.cpp'
s = rd(p)
s = patch(s, r'FLog\("RPC masuk id=%u terdaftar=%d \(kemungkinan mod kendaraan runtime\)", idChk, rpcIndex != UNDEFINED_RPC_INDEX \? 1 : 0\);',
 '''FLog("RPC masuk id=%u terdaftar=%d (kemungkinan mod kendaraan runtime)", idChk, rpcIndex != UNDEFINED_RPC_INDEX ? 1 : 0);
				{
					char acroHex[3 * 64 + 8]; int acroN = length < 64 ? length : 64; int acroP = 0;
					for (int hi = 0; hi < acroN; hi++) acroP += snprintf(acroHex + acroP, 4, "%02X ", (unsigned char)data[hi]);
					acroHex[acroP] = 0;
					char acroTxt[65]; int acroT = 0;
					for (int hi = 0; hi < acroN && acroT < 64; hi++) acroTxt[acroT++] = (data[hi] >= 32 && data[hi] < 127) ? data[hi] : '.';
					acroTxt[acroT] = 0;
					FLog("RPC HEX id=%u panjang=%d: %s | %s", idChk, length, acroHex, acroTxt);
				}''', 'rpc hex dump')
wr(p, s)
print('OK  v4.33: hex dump RPC tak dikenal')

# ============================================================================================
# BAGIAN 72 (v4.34): lampu belakang nyala terus, log gaya bertarung (crash tinju 0.3.DL), alasan gagal unduh audio
# ============================================================================================
p = S + '/game/Entity/CVehicleGTA.cpp'
s = rd(p)
s = patch(s, r'void CVehicle__DoVehicleLights_hook\(CVehicleGTA\* thiz, CMatrix \*matVehicle, uint32 nLightFlags\)\s*\{.*?\n\}\n',
'''void CVehicle__DoVehicleLights_hook(CVehicleGTA* thiz, CMatrix *matVehicle, uint32 nLightFlags)
{
    // mesin dipaksa hidup hanya bila lampu memang dinyalakan server; kalau tidak, lampu belakang ikut nyala terus.
    // pedal rem kendaraan tanpa pengemudi diabaikan saat render lampu (game memberi nilai > 0 pada mobil parkir).
    uint8_t old = thiz->m_nVehicleFlags.bEngineOn;
    float oldBrake = thiz->m_fBreakPedal;
    if (thiz->m_nVehicleFlags.bLightsOn) thiz->m_nVehicleFlags.bEngineOn = 1;
    if (!thiz->pDriver) thiz->m_fBreakPedal = 0.0f;
    CVehicle__DoVehicleLights(thiz, matVehicle, nLightFlags);
    thiz->m_nVehicleFlags.bEngineOn = old;
    thiz->m_fBreakPedal = oldBrake;
}
''', 'DoVehicleLights lampu belakang')
wr(p, s)

p = S + '/net/scriptrpc.cpp'
s = rd(p)
s = patch(s, r'(\tif \(pPlayerPed\) \{\n\t\tpPlayerPed->SetFightingStyle\(byteStyle\);)',
'''	FLog("FIGHTSTYLE: pemain=%d gaya=%d", (int)PlayerID, (int)byteStyle);
	if (!(byteStyle == 4 || byteStyle == 5 || byteStyle == 6 || byteStyle == 7 || byteStyle == 15 || byteStyle == 16))
	{
		FLog("FIGHTSTYLE: gaya %d tidak dikenal game, dipakai 4 (normal)", (int)byteStyle);
		byteStyle = 4;
	}
	if (pPlayerPed) {
		pPlayerPed->SetFightingStyle(byteStyle);''', 'fightstyle clamp')
wr(p, s)

p = S + '/net/remoteplayer.cpp'
s = rd(p)
s = patch(s, r'\t\tif \(byteFightingStyle != 4\) \{\n\t\t\tpPlayerPed->SetFightingStyle\(byteFightingStyle\);',
'''		FLog("FIGHTSTYLE: spawn pemain=%d gaya=%d", (int)m_PlayerID, (int)byteFightingStyle);
		if (byteFightingStyle != 4 && (byteFightingStyle == 5 || byteFightingStyle == 6 || byteFightingStyle == 7 || byteFightingStyle == 15 || byteFightingStyle == 16)) {
			pPlayerPed->SetFightingStyle(byteFightingStyle);''', 'fightstyle spawn')
wr(p, s)

p = M + '/java/com/samp/mobile/game/SAMP.java'
s = rd(p)
s = patch(s, r'            if \(c == null \|\| c\.getResponseCode\(\) != 200\) return null;',
          '            if (c == null) { acroLastErr = "koneksi null"; return null; }\n            if (c.getResponseCode() != 200) { acroLastErr = "HTTP " + c.getResponseCode(); return null; }', 'java err http')
s = patch(s, r'        \} catch \(Throwable t\) \{\n            return null;\n        \} finally \{\n            if \(c != null\) c\.disconnect\(\);',
          '        } catch (Throwable t) {\n            acroLastErr = String.valueOf(t);\n            return null;\n        } finally {\n            if (c != null) c.disconnect();', 'java err catch')
s = patch(s, r'    public String acroFetch\(String urlStr\) \{',
          '    public String acroLastErr = "";\n    public String acroGetErr() { return acroLastErr; }\n    public String acroFetch(String urlStr) {\n        acroLastErr = "";', 'java err field')
s = patch(s, r'java\.io\.File f = new java\.io\.File\(getCacheDir\(\), "acro_stream\.mp3"\);',
          'java.io.File f = new java.io.File(getCacheDir(), "acro_stream_" + (System.currentTimeMillis() % 100000) + ".mp3");', 'java file unik')
wr(p, s)

p = S + '/audiostream.cpp'
s = rd(p)
s = patch(s, r'\t\telse FLog\("Audio: unduh Java gagal \(stream langsung/terlalu besar/tidak terjangkau\)"\);',
r'''		else
		{
			FLog("Audio: unduh Java gagal (stream langsung/terlalu besar/tidak terjangkau)");
			acroLogJavaErr();
		}''', 'audio log alasan')
s = patch(s, r'(bool acroJavaFetch\()',
r'''void acroLogJavaErr()
{
	JNIEnv* env = nullptr; bool attached = false;
	if (javaVM->GetEnv((void**)&env, JNI_VERSION_1_6) != JNI_OK) { if (javaVM->AttachCurrentThread(&env, nullptr) != JNI_OK) return; attached = true; }
	jclass cls = env->GetObjectClass(pJavaWrapper->activity);
	jmethodID mid = cls ? env->GetMethodID(cls, "acroGetErr", "()Ljava/lang/String;") : nullptr;
	if (mid)
	{
		jstring r = (jstring)env->CallObjectMethod(pJavaWrapper->activity, mid);
		if (env->ExceptionCheck()) { env->ExceptionClear(); r = nullptr; }
		if (r) { const char* c = env->GetStringUTFChars(r, 0); FLog("Audio: alasan gagal unduh Java: %s", c); env->ReleaseStringUTFChars(r, c); env->DeleteLocalRef(r); }
	}
	else if (env->ExceptionCheck()) env->ExceptionClear();
	if (cls) env->DeleteLocalRef(cls);
	if (attached) javaVM->DetachCurrentThread();
}

bool acroJavaFetch(''', 'audio func err')
wr(p, s)
print('OK  v4.34: lampu belakang, fightstyle, alasan unduh audio')

# ============================================================================================
# BAGIAN 73 (v4.34): versi di layar loading (pojok kanan atas) mengikuti versi patch.
# ============================================================================================
# VERSI 'v4.34' -> versionName '0.4.34' ; versionCode = 1000 + nomor build supaya selalu naik di atas 105 lama.
_vn = '0.' + VERSI.lstrip('v')
_vc = 1000 + int(VERSI.split('.')[-1])
p = 'app/build.gradle'
s = rd(p)
s = patch(s, r'versionName "[^"]*"', 'versionName "%s"' % _vn, 'versionName')
s = patch(s, r'versionCode \d+', 'versionCode %d' % _vc, 'versionCode')
wr(p, s)
print('OK  versi layar loading: %s (kode %d)' % (_vn, _vc))

# ============================================================================================
# BAGIAN 74 (v4.35): lampu belakang (tekstur menyala hanya bila benar-benar menyala), gembok textdraw, plat nomor dari server
# ============================================================================================
# 74a. DoTailLightEffect versi sendiri selalu mengembalikan true -> tekstur lampu belakang selalu "menyala" saat mobil dikemudikan.
#      Kembalikan true hanya bila lampu/rem/mundur memang aktif.
p = S + '/game/Entity/CVehicleGTA.cpp'
s = rd(p)
s = patch(s, r'    uint8_t alpha = \(thisVehicle->m_fBreakPedal > 0\) \? 200 : 96;\n    if \(thisVehicle->GetLightsStatus\(\) \|\| \(thisVehicle->m_fBreakPedal > 0 && thisVehicle->pDriver\)\) \{',
          '    bool acroLit = false;\n    uint8_t alpha = (thisVehicle->m_fBreakPedal > 0) ? 200 : 96;\n    if (thisVehicle->GetLightsStatus() || (thisVehicle->m_fBreakPedal > 0 && thisVehicle->pDriver)) {\n        acroLit = true;', 'taillight lit 1')
s = patch(s, r'(m_pHandlingData->m_transmissionData\.m_fCurrentSpeed < -0\.01\) \{)',
          r'\1 acroLit = true;' if False else 'm_pHandlingData->m_transmissionData.m_fCurrentSpeed < -0.01) {\n        acroLit = true;', 'taillight lit 2')
s = patch(s, r'    \}\n    return true;\n\}\n\nvoid CVehicleGTA::InjectHooks\(\) \{', '    }\n    return acroLit;\n}\n\nvoid CVehicleGTA::InjectHooks() {', 'taillight lit 3')

# 74c. plat nomor kustom dari server (RPC SetVehicleNumberPlate) menggantikan plat acak game
s = patch(s, r'void CVehicleGTA::InjectHooks\(\) \{',
r"""#include <dlfcn.h>
#include <unordered_map>
#include <string>
#include "main.h"
#include "game/game.h"
#include "net/netgame.h"
#include "net/vehiclepool.h"
extern CNetGame* pNetGame;

static RpMaterial* g_acroPlateMat = nullptr;
static RwTexture*  g_acroPlateOld = nullptr;
static std::unordered_map<const void*, VEHICLEID> g_acroPlateIds;
static std::unordered_map<std::string, RwTexture*> g_acroPlateTex;

static CVehicle* AcroFindSampVehicle(CVehicleGTA* thiz)
{
    CVehiclePool* pool = (pNetGame ? pNetGame->GetVehiclePool() : nullptr);
    if (!pool) return nullptr;
    auto it = g_acroPlateIds.find(thiz);
    if (it != g_acroPlateIds.end())
    {
        CVehicle* v = pool->GetAt(it->second);
        if (v && v->m_pVehicle == thiz) return v;
    }
    for (int i = 0; i < MAX_VEHICLES; i++)
    {
        CVehicle* v = pool->GetAt(i);
        if (v && v->m_pVehicle == thiz) { g_acroPlateIds[thiz] = (VEHICLEID)i; return v; }
    }
    return nullptr;
}

void CAutomobile__CustomCarPlate_Before_hook(CVehicleGTA* thiz, CVehicleModelInfo* mi)
{
    g_acroPlateMat = nullptr;
    if (!thiz || !mi || !mi->m_pPlateMaterial) return;
    CVehicle* v = AcroFindSampVehicle(thiz);
    if (!v || !v->m_szPlateText[0]) return;

    std::string key(v->m_szPlateText);
    key += (char)('A' + (mi->m_nPlateType & 15));
    RwTexture* tex = nullptr;
    auto it = g_acroPlateTex.find(key);
    if (it != g_acroPlateTex.end()) tex = it->second;
    else
    {
        static auto fn = (RwTexture* (*)(char*, unsigned char))dlsym(dlopen("libGTASA.so", RTLD_NOW | RTLD_NOLOAD), "_ZN17CCustomCarPlateMgr18CreatePlateTextureEPch");
        if (fn)
        {
            char buf[9]; memset(buf, ' ', 8); buf[8] = 0;
            size_t n = strlen(v->m_szPlateText); if (n > 8) n = 8;
            memcpy(buf, v->m_szPlateText, n);
            tex = fn(buf, mi->m_nPlateType);
        }
        FLog("PLAT: teks='%s' tipe=%d tekstur=%p fungsi=%p", v->m_szPlateText, (int)mi->m_nPlateType, (void*)tex, (void*)fn);
        g_acroPlateTex[key] = tex; // simpan juga hasil null supaya tidak dicoba terus
    }
    if (!tex) return;
    g_acroPlateMat = mi->m_pPlateMaterial;
    g_acroPlateOld = g_acroPlateMat->texture;
    g_acroPlateMat->texture = tex;
}

void CAutomobile__CustomCarPlate_After_hook(CVehicleGTA* thiz, CVehicleModelInfo* mi)
{
    if (g_acroPlateMat) { g_acroPlateMat->texture = g_acroPlateOld; g_acroPlateMat = nullptr; }
}

void CVehicleGTA::InjectHooks() {
    CHook::Redirect("_ZN11CAutomobile35CustomCarPlate_BeforeRenderingStartEP17CVehicleModelInfo", &CAutomobile__CustomCarPlate_Before_hook);
    CHook::Redirect("_ZN11CAutomobile33CustomCarPlate_AfterRenderingStopEP17CVehicleModelInfo", &CAutomobile__CustomCarPlate_After_hook);""", 'plat hook')
wr(p, s)

# RET lama untuk dua fungsi plat harus dihapus, kalau tidak hook di atas ditimpa
p = S + '/game/patches.cpp'
s = rd(p)
s = patch(s, r'    CHook::RET\("_ZN11CAutomobile35CustomCarPlate_BeforeRenderingStartEP17CVehicleModelInfo"\);[^\n]*\n    CHook::RET\("_ZN11CAutomobile33CustomCarPlate_AfterRenderingStopEP17CVehicleModelInfo"\);[^\n]*\n', '', 'plat hapus RET')
wr(p, s)

# 74b. gembok semua saat textdraw ditampilkan ulang: tekstur dilepas DUA kali (destruktor + DestroyTextDrawTexture) padahal refCount hanya naik sekali
p = S + '/game/textdraw.cpp'
s = rd(p)
s = patch(s, r'    if \(m_TextDrawData\.iTextureSlot != -1 && m_TextDrawData\.iTextureSlot != 0x0 && TextDrawTexture\[m_TextDrawData\.iTextureSlot\]\) RwTextureDestroy\(\(RwTexture\*\)TextDrawTexture\[m_TextDrawData\.iTextureSlot\]\);\n', '', 'textdraw double destroy')
wr(p, s)
print('OK  v4.35: lampu belakang, gembok textdraw, plat nomor server')

# ============================================================================================
# BAGIAN 75 (v4.36): damage PC -> Android tidak masuk padahal paket BULLET (hit pemain lokal) sampai.
#  Log: BULLET dari=0 senjata=30 tipeHit=1 target=<id lokal>, tetapi tidak pernah ada baris DMG/TAKE untuk senjata api,
#  artinya peluru palsu di sisi Android tidak memicu ComputeDamageResponse.
#  Perbaikan: bila dalam 120 ms setelah BULLET yang menarget pemain lokal tidak ada TAKE dari jalur normal,
#  client mengirim TAKE sendiri (faktor standar senjata) dan mengurangi armor/HP lokal.
# ============================================================================================
p = S + '/game/hooks.cpp'
s = rd(p)
s = patch(s, r'static float AcroGunFactor\(int w, float def\)', 'float AcroGunFactor(int w, float def)', 'AcroGunFactor non-static')
s = patch(s, r'(\t\tPlayerID = FindPlayerIDFromGtaPtr\(pDamager\);\n)',
          '\t\tPlayerID = FindPlayerIDFromGtaPtr(pDamager);\n\t\tif ((int)calculator->m_weaponType >= 22 && (int)calculator->m_weaponType <= 34) g_acroLastTakeTick = GetTickCount();\n', 'tandai TAKE normal')
s = patch(s, r'bool ComputeDamageResponse\(CPedDamageResponseCalculator\* calculator, CPedGTA\* pPed\)',
          'extern uint32_t g_acroLastTakeTick;\nbool ComputeDamageResponse(CPedDamageResponseCalculator* calculator, CPedGTA* pPed)', 'extern tick')
wr(p, s)

p = S + '/net/netgame.cpp'
s = rd(p)
s = patch(s, r'void CNetGame::Process\(\)\n\{',
r"""uint32_t g_acroLastTakeTick = 0;
extern CNetGame* pNetGame;
extern float AcroGunFactor(int w, float def);
struct AcroPendBullet { uint32_t tick; uint8_t weapon; PLAYERID shooter; };
static AcroPendBullet g_acroPend[32];
static int g_acroPendN = 0;

static void AcroProcessPendingBullets()
{
	if (g_acroPendN <= 0) return;
	uint32_t now = GetTickCount();
	int keep = 0;
	for (int i = 0; i < g_acroPendN; i++)
	{
		AcroPendBullet b = g_acroPend[i];
		if (g_acroLastTakeTick && (int32_t)(g_acroLastTakeTick - b.tick) >= 0) continue; // jalur normal sudah mengirim TAKE
		if (now - b.tick < 120) { g_acroPend[keep++] = b; continue; }

		CPlayerPool* pp = (pNetGame ? pNetGame->GetPlayerPool() : nullptr);
		CLocalPlayer* lp = pp ? pp->GetLocalPlayer() : nullptr;
		CPlayerPed* ped = lp ? lp->GetPlayerPed() : nullptr;
		if (!ped || ped->IsDead()) continue;

		float factor = AcroGunFactor((int)b.weapon, 10.0f);
		float dmg = factor * 0.33f;
		FLog("DAMAGE cadangan: tembakan dari=%d senjata=%d tidak memicu TAKE normal, kirim TAKE %.2f", (int)b.shooter, (int)b.weapon, dmg);
		lp->SendTakeDamageEvent(b.shooter, factor, (int)b.weapon, 3);

		float armour = ped->GetArmour();
		if (armour > 0.0f)
		{
			float used = (armour < dmg) ? armour : dmg;
			ped->SetArmour(armour - used);
			dmg -= used;
		}
		if (dmg > 0.0f)
		{
			float hp = ped->GetHealth() - dmg;
			ped->SetHealth(hp > 0.0f ? hp : 0.0f);
		}
	}
	g_acroPendN = keep;
}

void CNetGame::Process()
{
	AcroProcessPendingBullets();""", 'pending bullet proses')
s = patch(s, r'(\tCPlayerPool\* pPlayerPool = GetPlayerPool\(\);\n\tCRemotePlayer\* pRemotePlayer = pPlayerPool->GetAt\(PlayerID\);\n\tif \(pRemotePlayer\)\n\t\tpRemotePlayer->StoreBulletFullSyncData\(&btSync\);)',
r"""	CPlayerPool* pPlayerPool = GetPlayerPool();
	if (btSync.byteHitType == BULLET_HIT_TYPE_PLAYER && pPlayerPool && btSync.PlayerID == pPlayerPool->GetLocalPlayerID() &&
		btSync.byteWeaponID >= 22 && btSync.byteWeaponID <= 34 && g_acroPendN < 32)
	{
		g_acroPend[g_acroPendN].tick = GetTickCount();
		g_acroPend[g_acroPendN].weapon = btSync.byteWeaponID;
		g_acroPend[g_acroPendN].shooter = PlayerID;
		g_acroPendN++;
	}
	CRemotePlayer* pRemotePlayer = pPlayerPool->GetAt(PlayerID);
	if (pRemotePlayer)
		pRemotePlayer->StoreBulletFullSyncData(&btSync);""", 'pending bullet catat')
wr(p, s)
print('OK  v4.36: damage cadangan PC -> Android')

# ============================================================================================
# BAGIAN 76 (v4.37): PlayerPlaySound (RPC 16) tidak pernah dimainkan.
#  Penyebab: handler ScrPlayerPlaySound hanya membaca data lalu kosong (komentar sub_100A1B90, tidak ada panggilan).
#  Server yang memakai PlayerPlaySound (mis. musik "Bike and Boat School Level Results" di UIF) jadi hening di Android.
#  Perbaikan: log "SUARA: ..." lalu mainkan. Posisi 0,0,0 = frontend (tanpa posisi) lewat
#  CAudioEngine::ReportFrontendAudioEvent bila simbolnya ada; bila tidak, pakai opcode play_sound di posisi pemain.
# ============================================================================================
p = S + '/net/scriptrpc.cpp'
s = rd(p)
s = patch(s, r'\t// sub_100A1B90\(pGame->field_0, a2, a3, a4, a5\);\n',
r"""	FLog("SUARA: PlayerPlaySound id=%d pos=%.1f,%.1f,%.1f", iSound, fX, fY, fZ);
	if (!pGame || !pGame->FindPlayerPed() || !pGame->FindPlayerPed()->m_pPed) return;
	if (fX == 0.0f && fY == 0.0f && fZ == 0.0f)
	{
		static auto fe = (void (*)(void*, int, float, float))dlsym(dlopen("libGTASA.so", RTLD_NOW | RTLD_NOLOAD), "_ZN12CAudioEngine24ReportFrontendAudioEventEiff");
		static void* eng = dlsym(dlopen("libGTASA.so", RTLD_NOW | RTLD_NOLOAD), "AudioEngine");
		FLog("SUARA: frontend fungsi=%p engine=%p", (void*)fe, eng);
		if (fe && eng)
		{
			fe(eng, iSound, 0.0f, 1.0f);
			return;
		}
		RwMatrix m = pGame->FindPlayerPed()->m_pPed->GetMatrix().ToRwMatrix();
		pGame->PlaySound(iSound, m.pos.x, m.pos.y, m.pos.z);
		return;
	}
	pGame->PlaySound(iSound, fX, fY, fZ);
""", 'PlayerPlaySound dimainkan')
s = patch(s, r'#include "\.\./audiostream\.h"\n', '#include "../audiostream.h"\n#include <dlfcn.h>\n', 'include dlfcn')
wr(p, s)

print('OK  v4.37: PlayerPlaySound dimainkan + log SUARA')

# ============================================================================================
# BAGIAN 77 (v4.38): lampu rem menyala saat mundur (tidak realistis).
#  Log LAMPU: saat mundur 'gas=0 rem=1 | pedalGas=-1.00 pedalRem=1.00' -> tombol rem PC dipakai game sebagai gas negatif (mundur),
#  tetapi kode remote kita ikut mengisi pedal rem=1 sehingga tekstur lampu belakang merah menyala.
#  Perbaikan: pedal rem hanya 1 bila tidak sedang mundur (gas pedal >= 0); DoTailLightEffect tidak lagi menyala karena mundur.
# ============================================================================================
p = S + '/net/vehiclepool.cpp'
s = rd(p)
s = patch(s, r'pVehicle->m_pVehicle->m_fBreakPedal = RemotePlayerKeys\[acNum\]\.bKeys\[KEY_JUMP\] \? 1\.0f : 0\.0f;',
          'pVehicle->m_pVehicle->m_fBreakPedal = (RemotePlayerKeys[acNum].bKeys[KEY_JUMP] && pVehicle->m_pVehicle->m_fGasPedal > -0.01f) ? 1.0f : 0.0f;', 'rem tidak saat mundur (vehiclepool)')
wr(p, s)

p = S + '/game/pad.cpp'
s = rd(p)
s = patch(s, r'pVehicle->m_fBreakPedal = acBrake \? 1\.0f : 0\.0f;',
          'pVehicle->m_fBreakPedal = (acBrake && pVehicle->m_fGasPedal > -0.01f) ? 1.0f : 0.0f;', 'rem tidak saat mundur (pad)')
wr(p, s)

p = S + '/game/Entity/CVehicleGTA.cpp'
s = rd(p)
s = patch(s, r'm_pHandlingData->m_transmissionData\.m_fCurrentSpeed < -0\.01\) \{\n        acroLit = true;',
          'm_pHandlingData->m_transmissionData.m_fCurrentSpeed < -0.01) {', 'lampu mundur tidak merah')
wr(p, s)
print('OK  v4.38: rem tidak menyala saat mundur')

# ============================================================================================
# ============================================================================================
# BAGIAN 78 (diagnostik dari commit Hachiroku, dulu "v4.36"): join metadata + opaque server packet diagnostics
#  - Catat metadata ClientJoin yang benar-benar akan dikirim (tanpa challenge/auth key).
#  - Tandai paket server ID 254 yang sebelumnya terlihat membawa URL anticheat.
#  - Tidak mengubah payload, identitas platform, respons, atau keputusan anticheat.
# ============================================================================================
p = S + '/net/netgame.cpp'
s = rd(p)
if 'ACRO_DIAG_JOIN_TX_V1' not in s:
    s = patch_keep(
        s,
        r'(\tNetwork::OnRaknetRpc\(RPC_ClientJoin, bsSend\);\n)',
        lambda m: '\t// ACRO_DIAG_JOIN_TX_V1: metadata only; never log challenge/auth key.\n'
                  '\tFLog("[DIAG][JOIN_TX] protocol=%d mod=%u version=%s version_len=%u join_bits=%u",\n'
                  '\t\tiVersion, (unsigned)byteMod, (pSettings ? pSettings->Get().szVersion : SAMP_VERSION),\n'
                  '\t\t(unsigned)byteClientVerLen, (unsigned)bsSend.GetNumberOfBitsUsed());\n' + m.group(1),
        'diag ClientJoin metadata')
    wr(p, s)

p = S + '/net/netgame.cpp'
s = rd(p)
if 'ACRO_DIAG_PACKET_254_V1' not in s:
    s = patch_keep(
        s,
        r'(\t\tpacketIdentifier = GetPacketID\(pkt\);\n)',
        lambda m: m.group(1) + '''\t\t// ACRO_DIAG_PACKET_254_V1: observe only; do not consume or answer opaque server packets.
\t\tif (packetIdentifier == 254) {
\t\t\tstatic unsigned int s_acroOpaque254Count = 0;
\t\t\tif (s_acroOpaque254Count < 12) {
\t\t\t\tFLog("[DIAG][SERVER_PACKET] id=254 bytes=%u tick=%u (payload left to normal dispatcher)",
\t\t\t\t\t(unsigned)(pkt ? pkt->length : 0), GetTickCount());
\t\t\t\ts_acroOpaque254Count++;
\t\t\t}
\t\t}
''' + m.group(1),
        'diag opaque server packet 254')
    wr(p, s)
print('OK  diag: ClientJoin metadata + packet 254 observation only')
