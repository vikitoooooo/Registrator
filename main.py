import os
import json
import random
import math
import tkinter as tk
from tkinter import messagebox, ttk, filedialog
from PIL import Image, ImageTk, ImageDraw

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PRESETS_DIR = os.path.join(BASE_DIR, "presets")
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")

DEFAULT_PRESET_FILENAME = "bg_flexible.json"
os.makedirs(PRESETS_DIR, exist_ok=True)

STANDARD_LETTERS = ["A", "B", "C", "E", "H", "K", "M", "P", "T", "X"]

root = None
entry_plate = None
entry_year = None
label_preview = None
preset_menu = None
combo_main_region = None
entry_res_pct = None

# Динамично състояние
current_preset = {}
active_sub_idx = 0
wireframe_enabled = False
active_boxes_coords = [] 
selected_symbol_idx = 0  
last_mouse_x = 0
current_editing_len = "7"

SYMBOL_CACHE = {}

def get_cached_symbol(char):
    if char not in SYMBOL_CACHE:
        symbol_path = os.path.join(BASE_DIR, "symbols", f"{char}.png")
        if not os.path.exists(symbol_path):
            symbol_path = os.path.join(BASE_DIR, "symbols", f"{char.lower()}.png")
            
        if os.path.exists(symbol_path):
            img_char = Image.open(symbol_path).convert("RGBA")
            bbox = img_char.getbbox()
            if bbox: img_char = img_char.crop(bbox)
            SYMBOL_CACHE[char] = img_char
        else:
            SYMBOL_CACHE[char] = None
            
    return SYMBOL_CACHE[char]

def lerp(a, b, t):
    return a + t * (b - a)

def calculate_sub_weight_for_year(sub, year):
    ranges = sub.get("years_probability", [])
    if not ranges: return 0.0
    for r in ranges:
        try:
            s_yr = int(r.get("start_year", 2000))
            e_yr = int(r.get("end_year", 2026))
            s_wt = float(r.get("start_weight", 0))
            e_wt = float(r.get("end_weight", 0))
        except (ValueError, TypeError): continue

        if s_yr <= year <= e_yr:
            if s_yr == e_yr: return float(s_wt)
            t = (year - s_yr) / float(e_yr - s_yr)
            return max(0.0, lerp(s_wt, e_wt, t))
    return 0.0

def save_config(filename):
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump({"last_preset": filename}, f, indent=4)
    except Exception: pass

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f).get("last_preset")
        except Exception: pass
    return DEFAULT_PRESET_FILENAME

def create_default_preset_file_if_missing():
    default_path = os.path.join(PRESETS_DIR, DEFAULT_PRESET_FILENAME)
    if not os.path.exists(default_path):
        data = {
            "filename": DEFAULT_PRESET_FILENAME,
            "name": "BG Flexible",
            "sub_presets": [
                {
                    "id": "flexible_default",
                    "name": "Стандартен / Гъвкав",
                    "years_probability": [
                        {"start_year": 2008, "end_year": 2026, "start_weight": 10, "end_weight": 98}
                    ],
                    "template": "template-temp.png",
                    "base_x_mm": 60,
                    "char_y_mm": 18,
                    "target_char_h_mm": 75,
                    "year_freeroam": True,
                    "year_x_pct": 82.0,
                    "year_y_pct": 35.0,
                    "year_digit_h_pct": 30.0,
                    "year_gap_pct": 1.0,
                    "regions": ["CB", "CA", "C", "PB", "B", "E", "TX"],
                    "layouts": {
                        "7": {
                            "global_offset_x": 0, "global_offset_y": 0,
                            "symbols": [
                                [43, 7, 0, 0, 0, True, False, False],  
                                [43, 7, 0, 0, 0, True, False, False],
                                [43, 7, 0, 0, 0, True, False, False],  
                                [47, 23, 0, 0, 0, False, False, False],
                                [43, 7, 0, 0, 0, True, False, False],  
                                [43, 15, 0, 0, 0, True, False, False],
                                [43, 0, 0, 0, 0, True, False, False]
                            ]
                        }
                    }
                }
            ]
        }
        try:
            with open(default_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
        except Exception as e: pass

def save_preset_to_file(preset_data, filename):
    path = os.path.join(PRESETS_DIR, filename)
    try:
        preset_data["filename"] = filename
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(preset_data, f, indent=4, ensure_ascii=False)
        save_config(filename)
        return True
    except Exception as e:
        messagebox.showerror("Грешка при запис", f"Неуспешно записване: {e}")
        return False

def load_preset_from_file(filename):
    global current_preset, active_sub_idx, selected_symbol_idx, current_editing_len
    path = os.path.join(PRESETS_DIR, filename)
    if not os.path.exists(path):
        filename = DEFAULT_PRESET_FILENAME
        path = os.path.join(PRESETS_DIR, filename)

    try:
        with open(path, 'r', encoding='utf-8') as f:
            current_preset = json.load(f)
        current_preset["filename"] = filename
        
        active_sub_idx = 0
        sub = get_current_sub()
        available_lens = list(sub.get("layouts", {}).keys())
        current_editing_len = available_lens[0] if available_lens else "7"
        selected_symbol_idx = 0
        
        save_config(filename)
        update_region_dropdown_options()
        update_preview()
        if root:
            root.title(f"Генератор Pro - [{current_preset.get('name', filename)}]")
    except Exception as e:
        messagebox.showerror("Грешка при зареждане", f"Неуспешно зареждане на пресет '{filename}': {e}")

def get_current_sub():
    subs = current_preset.get("sub_presets", [])
    if 0 <= active_sub_idx < len(subs): return subs[active_sub_idx]
    return subs[0] if subs else {}

def get_active_layout_dict(sub, text_len):
    layouts = sub.get("layouts", {})
    str_len = str(text_len)
    if str_len in layouts: return layouts[str_len]
    if layouts:
        closest_key = min(layouts.keys(), key=lambda x: abs(int(x.split('_')[0]) - text_len))
        return layouts[closest_key]
    return {"global_offset_x": 0, "global_offset_y": 0, "symbols": []}

def update_region_dropdown_options():
    """Обновява списъка в Dropdown-а с областите от под-пресета."""
    if not combo_main_region: return
    sub = get_current_sub()
    regions = sub.get("regions", STANDARD_LETTERS)
    options = ["🎲 Безизходица (Стар алгоритъм)"] + regions
    combo_main_region['values'] = options
    combo_main_region.current(0)

# --- GENERATION LOGIC ---
def generate_plate_logic(plate_number, target_height=230, draw_wireframe=False):
    global active_boxes_coords
    text_clean = plate_number.upper().replace(" ", "")
    sub = get_current_sub()
    
    template_path = os.path.join(BASE_DIR, sub.get("template", ""))
    if not sub.get("template") or not os.path.exists(template_path):
        plate = Image.new("RGBA", (1050, 230), (245, 245, 245, 255))
    else:
        plate = Image.open(template_path).convert("RGBA")
        
    img_w, img_h = plate.size
    px_per_mm = img_h / 110.0
    
    target_char_h = int(sub.get("target_char_h_mm", 75) * px_per_mm)
    base_char_y = int(sub.get("char_y_mm", 18) * px_per_mm)
    
    if draw_wireframe:
        layout_data = sub.get("layouts", {}).get(current_editing_len, {"global_offset_x": 0, "global_offset_y": 0, "symbols": []})
    else:
        layout_data = get_active_layout_dict(sub, len(text_clean))
        
    active_symbols = layout_data.get("symbols", [])
    g_off_x = layout_data.get("global_offset_x", 0)
    g_off_y = layout_data.get("global_offset_y", 0)
        
    current_x_mm = sub.get("base_x_mm", 60)
    draw = ImageDraw.Draw(plate)
    chars = list(text_clean)
    
    if draw_wireframe: active_boxes_coords = []

    char_ptr = 0
    for i, spec in enumerate(active_symbols):
        max_w_mm = spec[0]
        next_gap_mm = spec[1]
        off_x_px = spec[2]
        off_y_px = spec[3]
        scale_w_px = spec[4]
        
        sector_x = int(current_x_mm * px_per_mm) + off_x_px + g_off_x
        max_w_px = int(max_w_mm * px_per_mm) + scale_w_px
        char_y = base_char_y + off_y_px + g_off_y
        if max_w_px < 5: max_w_px = 5
        
        if draw_wireframe:
            active_boxes_coords.append({
                "type": "symbol", "idx": i, "x1": sector_x, "y1": char_y, "x2": sector_x + max_w_px, "y2": char_y + target_char_h
            })

        if not draw_wireframe and char_ptr < len(chars):
            char = chars[char_ptr]
            char_ptr += 1
            img_char_orig = get_cached_symbol(char)

            if img_char_orig:
                img_char = img_char_orig.copy()
                char_w_px = int(target_char_h * (img_char.size[0] / img_char.size[1]))
                if char_w_px > max_w_px: char_w_px = max_w_px
                    
                img_char = img_char.resize((char_w_px, target_char_h), Image.Resampling.LANCZOS)
                final_x = sector_x + (max_w_px - char_w_px) // 2
                plate.paste(img_char, (final_x, char_y), img_char)

        if draw_wireframe:
            box_color = "green" if i == selected_symbol_idx else "yellow"
            draw.rectangle([sector_x, char_y, sector_x + max_w_px, char_y + target_char_h], outline=box_color, width=3)
            draw.text((sector_x + 3, char_y + 3), f"{i+1}", fill="red")
            
        current_x_mm += max_w_mm + next_gap_mm

    # РИСУВАНЕ НА ГОДИНАТА
    if sub.get("year_freeroam", False):
        year_str = "26"
        if entry_year:
            full_yr = entry_year.get().strip()
            if len(full_yr) >= 2: year_str = full_yr[-2:]

        yr_x_px = int((sub.get("year_x_pct", 82.0) / 100.0) * img_w)
        yr_y_px = int((sub.get("year_y_pct", 35.0) / 100.0) * img_h)
        yr_h_px = int((sub.get("year_digit_h_pct", 30.0) / 100.0) * img_h)
        yr_gap_px = int((sub.get("year_gap_pct", 1.0) / 100.0) * img_w)

        current_digit_x = yr_x_px

        for yr_digit in year_str:
            img_digit_orig = get_cached_symbol(yr_digit)
            if img_digit_orig:
                img_digit = img_digit_orig.copy()
                dw_px = int(yr_h_px * (img_digit.size[0] / img_digit.size[1]))
                img_digit = img_digit.resize((dw_px, yr_h_px), Image.Resampling.LANCZOS)
                
                if not draw_wireframe:
                    plate.paste(img_digit, (current_digit_x, yr_y_px), img_digit)
                
                current_digit_x += dw_px + yr_gap_px

        if draw_wireframe:
            total_yr_w = (current_digit_x - yr_gap_px) - yr_x_px
            draw.rectangle([yr_x_px, yr_y_px, yr_x_px + total_yr_w, yr_y_px + yr_h_px], outline="magenta", width=3)
            draw.text((yr_x_px + 2, yr_y_px + 2), "YEAR", fill="magenta")

    if target_height != img_h:
        aspect = img_w / img_h
        plate = plate.resize((int(target_height * aspect), target_height), Image.Resampling.BILINEAR if draw_wireframe else Image.Resampling.LANCZOS)
        
    return plate

# --- MOUSE EVENTS ---
def on_preview_click(event):
    global selected_symbol_idx, last_mouse_x
    if not wireframe_enabled: return
    scale_factor = 230.0 / 95.0
    click_x = event.x * scale_factor
    click_y = event.y * scale_factor
    
    for box in active_boxes_coords:
        if box["x1"] <= click_x <= box["x2"] and box["y1"] <= click_y <= box["y2"]:
            selected_symbol_idx = box["idx"]
            try:
                editor_combo.current(selected_symbol_idx)
                trigger_editor_slider_update()
            except: pass
            break
    last_mouse_x = event.x
    update_preview()

def on_preview_drag(event):
    global selected_symbol_idx, last_mouse_x
    if not wireframe_enabled: return
    delta_x_screen = event.x - last_mouse_x
    last_mouse_x = event.x
    scale_factor = 230.0 / 95.0
    delta_x_real = int(delta_x_screen * scale_factor)
    
    sub = get_current_sub()
    layout_data = sub.get("layouts", {}).get(current_editing_len, {"symbols": []})
    active_symbols = layout_data.get("symbols", [])
    if selected_symbol_idx < len(active_symbols):
        current_offset = active_symbols[selected_symbol_idx][2]
        new_offset = max(-300, min(300, current_offset + delta_x_real))
        active_symbols[selected_symbol_idx][2] = new_offset
        
        try:
            if slider_x and slider_x.winfo_exists():
                g_x = layout_data.get("global_offset_x", 0)
                slider_x.set(new_offset + g_x)
        except: pass
            
        update_preview()

def rebuild_preset_menu():
    if not preset_menu: return
    preset_menu.delete(0, tk.END)
    preset_menu.add_command(label="Редактирай текущ / Нов пресет", command=open_preset_editor_window)
    preset_menu.add_separator()
    files = [f for f in os.listdir(PRESETS_DIR) if f.endswith('.json')]
    for file in files:
        preset_menu.add_command(label=file.replace('.json', ''), command=lambda filename=file: load_preset_from_file(filename))

def generate_random_plate_text():
    """Генерира случаен номер. Взема предвид Избраната Главна Област или Стария Алгоритъм (Безизходица)."""
    global active_sub_idx
    subs = current_preset.get("sub_presets", [])
    if not subs: return "123T456"

    try: target_year = int(entry_year.get().strip())
    except ValueError: target_year = 2026

    sub_weights = [calculate_sub_weight_for_year(sub, target_year) for sub in subs]
    if sum(sub_weights) <= 0: sub_weights = [1.0] * len(subs)

    active_sub_idx = random.choices(range(len(subs)), weights=sub_weights, k=1)[0]
    sub = subs[active_sub_idx]

    region_list = sub.get("regions", STANDARD_LETTERS)
    if not region_list: region_list = STANDARD_LETTERS
    
    # ЛОГИКА ЗА ГЛАВНА ОБЛАСТ / БЕЗИЗХОДИЦА
    selected_main = combo_main_region.get() if combo_main_region else ""
    if not selected_main or "Безизходица" in selected_main:
        chosen_region = random.choice(region_list)
    else:
        # 90% шанс да бъде избраният регион, 10% шанс да бъде произволен от списъка
        if random.random() < 0.9 and selected_main in region_list:
            chosen_region = selected_main
        else:
            chosen_region = random.choice(region_list)

    needed_total_len = len(chosen_region) + 6
    layout_data = get_active_layout_dict(sub, needed_total_len)
    active_symbols = layout_data.get("symbols", [])
    
    result = []
    region_chars = list(chosen_region)
    reg_ptr = 0
    
    for spec in active_symbols:
        is_digit = spec[5]
        is_region = spec[6]
        
        if is_region:
            if reg_ptr < len(region_chars):
                result.append(region_chars[reg_ptr])
                reg_ptr += 1
            else:
                result.append(random.choice(STANDARD_LETTERS))
        elif is_digit:
            result.append(random.choice("0123456789"))
        else:
            result.append(random.choice(STANDARD_LETTERS))
            
    return "".join(result)

def on_pure_random_click():
    res_text = generate_random_plate_text()
    if entry_plate:
        entry_plate.delete(0, tk.END)
        entry_plate.insert(0, res_text)

# --- EDITOR WINDOW & TABS ---
editor_combo = None
slider_x = None
slider_y = None
slider_w = None
slider_g_x = None
slider_g_y = None
slider_yr_x = None
slider_yr_y = None
slider_yr_h = None
slider_yr_gap = None
combo_len = None
ent_regions = None
combo_sub = None
years_frame_container = None
years_entries_list = []

def trigger_editor_slider_update():
    sub = get_current_sub()
    layout_data = sub.get("layouts", {}).get(current_editing_len, {"global_offset_x": 0, "global_offset_y": 0, "symbols": []})
    active_symbols = layout_data.get("symbols", [])
    
    g_x = layout_data.get("global_offset_x", 0)
    g_y = layout_data.get("global_offset_y", 0)
    
    if slider_g_x: slider_g_x.set(g_x)
    if slider_g_y: slider_g_y.set(g_y)
    
    if slider_yr_x: slider_yr_x.set(sub.get("year_x_pct", 82.0))
    if slider_yr_y: slider_yr_y.set(sub.get("year_y_pct", 35.0))
    if slider_yr_h: slider_yr_h.set(sub.get("year_digit_h_pct", 30.0))
    if slider_yr_gap: slider_yr_gap.set(sub.get("year_gap_pct", 1.0))

    if not active_symbols or not editor_combo: return
    idx = int(editor_combo.get()) - 1
    if idx >= len(active_symbols): return
    spec = active_symbols[idx]
    
    px_per_mm = 230.0 / 110.0
    total_w_px = int(spec[0] * px_per_mm) + spec[4]

    if slider_x: slider_x.set(spec[2] + g_x)
    if slider_y: slider_y.set(spec[3] + g_y)
    if slider_w: slider_w.set(total_w_px)
    digit_var.set(spec[5])
    region_var.set(spec[6])

def sync_years_from_entries():
    sub = get_current_sub()
    new_years = []
    for row_widgets in years_entries_list:
        try:
            s_yr = int(row_widgets["start_y"].get().strip())
            e_yr = int(row_widgets["end_y"].get().strip())
            s_wt = float(row_widgets["start_w"].get().strip())
            e_wt = float(row_widgets["end_w"].get().strip())
            new_years.append({"start_year": s_yr, "end_year": e_yr, "start_weight": s_wt, "end_weight": e_wt})
        except ValueError: pass 
    sub["years_probability"] = new_years

def rebuild_years_entries_ui():
    global years_entries_list
    if not years_frame_container: return

    for widget in years_frame_container.winfo_children(): widget.destroy()

    years_entries_list = []
    sub = get_current_sub()
    ranges = sub.get("years_probability", [])

    headers = ["От Година", "До Година", "% в Start", "% в End", ""]
    for col_idx, h in enumerate(headers):
        lbl = tk.Label(years_frame_container, text=h, font=("Arial", 8, "bold"))
        lbl.grid(row=0, column=col_idx, padx=5, pady=2)

    for i, r in enumerate(ranges):
        row_idx = i + 1
        
        e_s_yr = tk.Entry(years_frame_container, width=8, justify="center")
        e_s_yr.insert(0, str(r.get("start_year", 2008)))
        e_s_yr.grid(row=row_idx, column=0, padx=3, pady=2)
        e_s_yr.bind("<KeyRelease>", lambda e: sync_years_from_entries())

        e_e_yr = tk.Entry(years_frame_container, width=8, justify="center")
        e_e_yr.insert(0, str(r.get("end_year", 2026)))
        e_e_yr.grid(row=row_idx, column=1, padx=3, pady=2)
        e_e_yr.bind("<KeyRelease>", lambda e: sync_years_from_entries())

        e_s_wt = tk.Entry(years_frame_container, width=8, justify="center")
        e_s_wt.insert(0, str(r.get("start_weight", 50)))
        e_s_wt.grid(row=row_idx, column=2, padx=3, pady=2)
        e_s_wt.bind("<KeyRelease>", lambda e: sync_years_from_entries())

        e_e_wt = tk.Entry(years_frame_container, width=8, justify="center")
        e_e_wt.insert(0, str(r.get("end_weight", 50)))
        e_e_wt.grid(row=row_idx, column=3, padx=3, pady=2)
        e_e_wt.bind("<KeyRelease>", lambda e: sync_years_from_entries())

        btn_del = tk.Button(years_frame_container, text="❌", bg="#dc3545", fg="white", font=("Arial", 8, "bold"),
                            command=lambda idx=i: remove_year_row(idx))
        btn_del.grid(row=row_idx, column=4, padx=3, pady=2)

        years_entries_list.append({"start_y": e_s_yr, "end_y": e_e_yr, "start_w": e_s_wt, "end_w": e_e_wt})

def add_year_row():
    sync_years_from_entries()
    sub = get_current_sub()
    sub.setdefault("years_probability", []).append({"start_year": 2008, "end_year": 2026, "start_weight": 50, "end_weight": 50})
    rebuild_years_entries_ui()

def remove_year_row(idx):
    sync_years_from_entries()
    sub = get_current_sub()
    if "years_probability" in sub and idx < len(sub["years_probability"]):
        sub["years_probability"].pop(idx)
        rebuild_years_entries_ui()

def open_preset_editor_window():
    global wireframe_enabled, editor_combo, slider_x, slider_y, slider_w, slider_g_x, slider_g_y
    global slider_yr_x, slider_yr_y, slider_yr_h, slider_yr_gap
    global digit_var, region_var, combo_len, ent_regions, combo_sub, years_frame_container
    
    wireframe_enabled = True
    update_preview()

    editor_win = tk.Toplevel(root)
    editor_win.title("Настройки на Пресет")
    editor_win.geometry("600x580")
    editor_win.resizable(False, False)
    editor_win.transient(root)

    def on_close():
        global wireframe_enabled
        wireframe_enabled = False
        update_region_dropdown_options()
        update_preview()
        editor_win.destroy()
        
    editor_win.protocol("WM_DELETE_WINDOW", on_close)

    def save_and_close():
        sync_years_from_entries()
        update_sub_fields()
        save_file = current_preset.get("filename", DEFAULT_PRESET_FILENAME)
        if save_preset_to_file(current_preset, save_file):
            rebuild_preset_menu()
            messagebox.showinfo("Успех", f"Промените са запазени във файл '{save_file}'!")
            on_close()

    frame_top = tk.Frame(editor_win, bg="#e9ecef", pady=8, padx=10)
    frame_top.pack(fill="x")

    tk.Label(frame_top, text="Вариант:", font=("Arial", 9, "bold"), bg="#e9ecef").pack(side=tk.LEFT, padx=5)
    subs = current_preset.get("sub_presets", [])
    combo_sub = ttk.Combobox(frame_top, values=[s.get("name") for s in subs], state="readonly", width=22)
    combo_sub.current(active_sub_idx if active_sub_idx < len(subs) else 0)
    combo_sub.pack(side=tk.LEFT, padx=5)

    def on_sub_changed(event):
        global active_sub_idx, current_editing_len, selected_symbol_idx
        sync_years_from_entries()
        active_sub_idx = combo_sub.current()
        sub = get_current_sub()
        
        ent_sub_name.delete(0, tk.END)
        ent_sub_name.insert(0, sub.get("name", ""))
        ent_bg.delete(0, tk.END)
        ent_bg.insert(0, sub.get("template", ""))
        ent_regions.delete(0, tk.END)
        ent_regions.insert(0, ", ".join(sub.get("regions", STANDARD_LETTERS)))
        
        combo_len['values'] = list(sub.get("layouts", {}).keys())
        if combo_len['values']:
            combo_len.set(combo_len['values'][0])
            current_editing_len = combo_len['values'][0]
            
        selected_symbol_idx = 0
        refresh_symbol_combo()
        rebuild_years_entries_ui()
        update_preview()

    combo_sub.bind("<<ComboboxSelected>>", on_sub_changed)

    notebook = ttk.Notebook(editor_win)
    notebook.pack(fill="both", expand=True, padx=10, pady=5)

    tab_main = tk.Frame(notebook, padx=10, pady=10)
    tab_year = tk.Frame(notebook, padx=10, pady=10)
    tab_boxes = tk.Frame(notebook, padx=10, pady=10)

    notebook.add(tab_main, text=" 📁 Основно & Преходи ")
    notebook.add(tab_year, text=" 🗓️ Година (Freeroam) ")
    notebook.add(tab_boxes, text=" 📐 Кутийки & Позиции ")

    frame_info = tk.LabelFrame(tab_main, text=" Информация за Варианта ", padx=10, pady=5)
    frame_info.pack(fill="x", pady=5)

    tk.Label(frame_info, text="Име:").grid(row=0, column=0, sticky="w", pady=2)
    ent_sub_name = tk.Entry(frame_info, width=20)
    ent_sub_name.grid(row=0, column=1, padx=5, pady=2)
    ent_sub_name.insert(0, get_current_sub().get("name", ""))

    tk.Label(frame_info, text="Фонов Шаблон:").grid(row=0, column=2, sticky="w", pady=2)
    ent_bg = tk.Entry(frame_info, width=18)
    ent_bg.grid(row=0, column=3, padx=5, pady=2)
    ent_bg.insert(0, get_current_sub().get("template", ""))

    tk.Label(frame_info, text="Региони:").grid(row=1, column=0, sticky="w", pady=2)
    ent_regions = tk.Entry(frame_info, width=45)
    ent_regions.grid(row=1, column=1, columnspan=3, sticky="w", padx=5, pady=2)
    ent_regions.insert(0, ", ".join(get_current_sub().get("regions", STANDARD_LETTERS)))

    def update_sub_fields(*args):
        sub = get_current_sub()
        sub["name"] = ent_sub_name.get().strip()
        sub["template"] = ent_bg.get().strip()
        parsed = [r.strip().upper() for r in ent_regions.get().split(",") if r.strip()]
        sub["regions"] = parsed

    ent_sub_name.bind("<KeyRelease>", update_sub_fields)
    ent_bg.bind("<KeyRelease>", update_sub_fields)
    ent_regions.bind("<KeyRelease>", update_sub_fields)

    frame_years = tk.LabelFrame(tab_main, text=" Вероятности по Години ", padx=10, pady=5)
    frame_years.pack(fill="both", expand=True, pady=5)

    years_frame_container = tk.Frame(frame_years)
    years_frame_container.pack(side=tk.LEFT, fill="both", expand=True)

    btn_add_year = tk.Button(frame_years, text="➕ Добави\nред", bg="#28a745", fg="white", font=("Arial", 8, "bold"), command=add_year_row, width=8)
    btn_add_year.pack(side=tk.RIGHT, padx=5, anchor="n")

    def save_year_freeroam_data(*args):
        sub = get_current_sub()
        sub["year_freeroam"] = year_enable_var.get()
        sub["year_x_pct"] = float(slider_yr_x.get())
        sub["year_y_pct"] = float(slider_yr_y.get())
        sub["year_digit_h_pct"] = float(slider_yr_h.get())
        sub["year_gap_pct"] = float(slider_yr_gap.get())
        update_preview()

    year_enable_var = tk.BooleanVar(value=get_current_sub().get("year_freeroam", True))
    tk.Checkbutton(tab_year, text="Показвай годината върху табелата", variable=year_enable_var, command=save_year_freeroam_data, font=("Arial", 10, "bold")).pack(anchor="w", pady=5)

    slider_yr_x = tk.Scale(tab_year, from_=0.0, to=100.0, resolution=0.1, orient=tk.HORIZONTAL, label="Година X Позиция (% от ширината)", command=save_year_freeroam_data)
    slider_yr_x.pack(fill="x", pady=2)

    slider_yr_y = tk.Scale(tab_year, from_=0.0, to=100.0, resolution=0.1, orient=tk.HORIZONTAL, label="Година Y Позиция (% от височината)", command=save_year_freeroam_data)
    slider_yr_y.pack(fill="x", pady=2)

    slider_yr_h = tk.Scale(tab_year, from_=5.0, to=80.0, resolution=0.1, orient=tk.HORIZONTAL, label="Височина на цифрите (% от височината)", command=save_year_freeroam_data)
    slider_yr_h.pack(fill="x", pady=2)

    slider_yr_gap = tk.Scale(tab_year, from_=-5.0, to=15.0, resolution=0.1, orient=tk.HORIZONTAL, label="Интервал между цифрите (%)", command=save_year_freeroam_data)
    slider_yr_gap.pack(fill="x", pady=2)

    frame_layout = tk.Frame(tab_boxes)
    frame_layout.pack(fill="x", pady=2)
    
    tk.Label(frame_layout, text="Дължина/Схема:", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=5)
    combo_len = ttk.Combobox(frame_layout, values=list(get_current_sub().get("layouts", {}).keys()), width=8, state="readonly")
    combo_len.set(current_editing_len)
    combo_len.pack(side=tk.LEFT)

    def on_layout_len_changed(event):
        global current_editing_len, selected_symbol_idx
        current_editing_len = combo_len.get()
        selected_symbol_idx = 0
        refresh_symbol_combo()
        update_preview()

    combo_len.bind("<<ComboboxSelected>>", on_layout_len_changed)

    def save_global_offsets(*args):
        sub = get_current_sub()
        if current_editing_len in sub.get("layouts", {}):
            sub["layouts"][current_editing_len]["global_offset_x"] = slider_g_x.get()
            sub["layouts"][current_editing_len]["global_offset_y"] = slider_g_y.get()
            trigger_editor_slider_update()
            update_preview()

    frame_global = tk.LabelFrame(tab_boxes, text=" Глобално изместване на целия номер ", padx=5, pady=2)
    frame_global.pack(fill="x", pady=5)
    
    slider_g_x = tk.Scale(frame_global, from_=-300, to=300, orient=tk.HORIZONTAL, label="Измести целия номер X", command=save_global_offsets)
    slider_g_x.pack(fill="x")
    slider_g_y = tk.Scale(frame_global, from_=-100, to=100, orient=tk.HORIZONTAL, label="Измести целия номер Y", command=save_global_offsets)
    slider_g_y.pack(fill="x")

    frame_indiv = tk.LabelFrame(tab_boxes, text=" Свойства на избрана кутийка ", padx=5, pady=2)
    frame_indiv.pack(fill="x", pady=5)

    frame_select = tk.Frame(frame_indiv)
    frame_select.pack(fill="x")
    tk.Label(frame_select, text="Кутийка №:").pack(side=tk.LEFT, padx=5)
    editor_combo = ttk.Combobox(frame_select, width=4, state="readonly")
    editor_combo.pack(side=tk.LEFT, padx=5)

    def global_set_idx(val):
        global selected_symbol_idx
        selected_symbol_idx = val

    editor_combo.bind("<<ComboboxSelected>>", lambda e: [global_set_idx(int(editor_combo.get())-1), trigger_editor_slider_update(), update_preview()])

    digit_var = tk.BooleanVar()
    region_var = tk.BooleanVar()

    def save_slider_data_to_preset(*args):
        sub = get_current_sub()
        layout_data = sub.get("layouts", {}).get(current_editing_len, {"symbols": []})
        active_symbols = layout_data.get("symbols", [])
        if not active_symbols or not editor_combo.get(): return
        idx = int(editor_combo.get()) - 1
        
        g_x = layout_data.get("global_offset_x", 0)
        g_y = layout_data.get("global_offset_y", 0)

        px_per_mm = 230.0 / 110.0
        base_w_px = int(active_symbols[idx][0] * px_per_mm)

        active_symbols[idx][2] = slider_x.get() - g_x
        active_symbols[idx][3] = slider_y.get() - g_y
        active_symbols[idx][4] = slider_w.get() - base_w_px
        active_symbols[idx][5] = digit_var.get()
        active_symbols[idx][6] = region_var.get()
        update_preview()

    tk.Checkbutton(frame_select, text="Цифра", variable=digit_var, command=save_slider_data_to_preset).pack(side=tk.LEFT, padx=5)
    tk.Checkbutton(frame_select, text="Регион", variable=region_var, command=save_slider_data_to_preset, fg="blue").pack(side=tk.LEFT, padx=5)

    slider_x = tk.Scale(frame_indiv, from_=-300, to=300, orient=tk.HORIZONTAL, label="Позиция Х", command=save_slider_data_to_preset)
    slider_x.pack(fill="x")
    slider_y = tk.Scale(frame_indiv, from_=-100, to=100, orient=tk.HORIZONTAL, label="Позиция Y", command=save_slider_data_to_preset)
    slider_y.pack(fill="x")
    slider_w = tk.Scale(frame_indiv, from_=10, to=150, orient=tk.HORIZONTAL, label="Ширина", command=save_slider_data_to_preset)
    slider_w.pack(fill="x")

    def refresh_symbol_combo():
        sub = get_current_sub()
        layout_data = sub.get("layouts", {}).get(current_editing_len, {"symbols": []})
        active_symbols = layout_data.get("symbols", [])
        total_symbols = len(active_symbols)
        editor_combo['values'] = [str(i) for i in range(1, total_symbols + 1)]
        if total_symbols > 0: 
            editor_combo.current(0)
            trigger_editor_slider_update()
        else:
            editor_combo.set("")

    frame_footer = tk.Frame(editor_win, bg="#dcdcdc", pady=8, padx=10)
    frame_footer.pack(fill="x", side=tk.BOTTOM)

    btn_cancel = tk.Button(frame_footer, text="Отказ", width=12, command=on_close)
    btn_cancel.pack(side=tk.RIGHT, padx=5)

    btn_save = tk.Button(frame_footer, text="💾 Запази Промените", bg="#28a745", fg="white", font=("Arial", 10, "bold"), width=20, command=save_and_close)
    btn_save.pack(side=tk.RIGHT, padx=5)

    refresh_symbol_combo()
    rebuild_years_entries_ui()

# --- MAIN APPLICATION UI & EXPORT LOGIC ---
current_plate_img = None
entry_sprite_count = None
entry_sprite_cols = None

def get_scaled_resolution_by_percentage(base_img_size):
    """Изчислява финалната резолюция спрямо въведения процент."""
    try:
        pct = float(entry_res_pct.get().strip())
        if pct <= 0: pct = 100.0
    except (ValueError, AttributeError):
        pct = 100.0
        
    scale = pct / 100.0
    target_w = int(base_img_size[0] * scale)
    target_h = int(base_img_size[1] * scale)
    return max(10, target_w), max(10, target_h)

def update_preview(*args):
    global current_plate_img
    if not entry_plate: return
    text_input = entry_plate.get().strip().replace(" ", "")
    
    try:
        plate_img = generate_plate_logic(text_input, target_height=230, draw_wireframe=wireframe_enabled)
        preview_h = 95
        aspect = plate_img.size[0] / plate_img.size[1]
        current_plate_img = ImageTk.PhotoImage(plate_img.resize((int(preview_h * aspect), preview_h), Image.Resampling.BILINEAR if wireframe_enabled else Image.Resampling.LANCZOS))
        label_preview.config(image=current_plate_img, text="")
    except Exception:
        if label_preview:
            label_preview.config(image="", text="Изчаква се въвеждане...")

def save_plate_image():
    if not entry_plate: return
    text_input = entry_plate.get().strip().replace(" ", "")
    if not text_input:
        messagebox.showwarning("Предупреждение", "Моля въведете номер на табела!")
        return

    # Рендиране на базовото изображение
    plate_img = generate_plate_logic(text_input, target_height=230, draw_wireframe=False)
    
    # Скалиране спрямо въведения процент от оригиналната резолюция
    target_w, target_h = get_scaled_resolution_by_percentage(plate_img.size)
    plate_img = plate_img.resize((target_w, target_h), Image.Resampling.LANCZOS)
    
    file_path = filedialog.asksaveasfilename(
        defaultextension=".png",
        filetypes=[("PNG Image", "*.png"), ("All Files", "*.*")],
        initialfile=f"{text_input}.png"
    )
    if file_path:
        try:
            plate_img.save(file_path)
            messagebox.showinfo("Успех", f"Изображението е запазено!\nРезолюция: {target_w}x{target_h} px ({entry_res_pct.get()}%)")
        except Exception as e:
            messagebox.showerror("Грешка", f"Грешка при запазване: {e}")

def generate_spritesheet():
    """Генерира спрайтшит (Spritesheet) скалиран по процент от оригиналната резолюция."""
    try:
        count = int(entry_sprite_count.get().strip())
        cols = int(entry_sprite_cols.get().strip())
        if count <= 0 or cols <= 0: raise ValueError
    except ValueError:
        messagebox.showerror("Грешка", "Моля въведете валидни числа за брой и колони!")
        return

    save_path = filedialog.asksaveasfilename(
        defaultextension=".png",
        filetypes=[("PNG Image", "*.png")],
        title="Запази Spritesheet като..."
    )
    if not save_path: return

    rows = math.ceil(count / cols)

    # Определяме размера на единична табела спрямо процента
    sample_img = generate_plate_logic("123T456", target_height=230, draw_wireframe=False)
    plate_w, plate_h = get_scaled_resolution_by_percentage(sample_img.size)

    spritesheet_w = cols * plate_w
    spritesheet_h = rows * plate_h
    spritesheet = Image.new("RGBA", (spritesheet_w, spritesheet_h), (0, 0, 0, 0))

    for i in range(count):
        rand_text = generate_random_plate_text()
        plate_img = generate_plate_logic(rand_text, target_height=230, draw_wireframe=False)
        
        # Скалиране според %
        plate_img = plate_img.resize((plate_w, plate_h), Image.Resampling.LANCZOS)

        col_idx = i % cols
        row_idx = i // cols
        x_pos = col_idx * plate_w
        y_pos = row_idx * plate_h

        spritesheet.paste(plate_img, (x_pos, y_pos), plate_img)

    try:
        spritesheet.save(save_path, "PNG")
        messagebox.showinfo("Успех", f"Успешно генериран Spritesheet!\nОбщ брой: {count}\nРазмер: {spritesheet_w}x{spritesheet_h} px")
    except Exception as e:
        messagebox.showerror("Грешка", f"Неуспешно запазване на Spritesheet: {e}")

root = tk.Tk()
root.title("Генератор на Регистрационни Номера Pro")
root.geometry("620x700")
root.resizable(False, False)

topbar = tk.Menu(root)
root.config(menu=topbar)
preset_menu = tk.Menu(topbar, tearoff=0)
topbar.add_cascade(label="Пресет (Presets)", menu=preset_menu)

create_default_preset_file_if_missing()
rebuild_preset_menu()

sv = tk.StringVar()
sv.trace_add("write", update_preview)

# GORNA LENTA ZA VAVEZDANE
frame_input = tk.Frame(root)
frame_input.pack(pady=8)

tk.Label(frame_input, text="Номер:").grid(row=0, column=0, padx=2)
entry_plate = tk.Entry(frame_input, textvariable=sv, font=("Arial", 11), width=10, justify="center")
entry_plate.grid(row=0, column=1, padx=3)
entry_plate.insert(0, "123T456")

tk.Label(frame_input, text="Година:").grid(row=0, column=2, padx=2)
entry_year = tk.Entry(frame_input, font=("Arial", 11), width=5, justify="center")
entry_year.grid(row=0, column=3, padx=3)
entry_year.insert(0, "2026")
entry_year.bind("<KeyRelease>", update_preview)

btn_pure_rand = tk.Button(frame_input, text="🎲 Рандом", bg="#28a745", fg="white", font=("Arial", 9, "bold"), command=on_pure_random_click)
btn_pure_rand.grid(row=0, column=4, padx=5)

# СЕЛЕКТОР ЗА ГЛАВНА ОБЛАСТ (РЕГИОН)
frame_region_select = tk.Frame(root)
frame_region_select.pack(pady=3)

tk.Label(frame_region_select, text="Главна Област (Регион):", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=5)
combo_main_region = ttk.Combobox(frame_region_select, width=28, state="readonly")
combo_main_region.pack(side=tk.LEFT, padx=5)

frame_preview_box = tk.LabelFrame(root, text=" Предварителен преглед ", font=("Arial", 9, "italic"), padx=10, pady=5)
frame_preview_box.pack(pady=5, fill="x", padx=20)
label_preview = tk.Label(frame_preview_box, text="Зареждане...")
label_preview.pack(expand=True)

label_preview.bind("<Button-1>", on_preview_click)
label_preview.bind("<B1-Motion>", on_preview_drag)

# --- RESOLUTION MANAGER (ПО ПРОЦЕНТИ) ---
frame_res = tk.LabelFrame(root, text=" Resolution Manager (% от оригиналната резолюция) ", font=("Arial", 9, "bold"), padx=10, pady=5)
frame_res.pack(fill="x", padx=20, pady=5)

tk.Label(frame_res, text="Размер (%):").grid(row=0, column=0, padx=5, pady=2)
entry_res_pct = tk.Entry(frame_res, width=8, justify="center", font=("Arial", 10, "bold"))
entry_res_pct.insert(0, "100")
entry_res_pct.grid(row=0, column=1, padx=5, pady=2)

tk.Label(frame_res, text="от оригинала (напр. 30%)", font=("Arial", 8, "italic"), fg="gray").grid(row=0, column=2, padx=5, pady=2)

btn_print = tk.Button(frame_res, text="💾 ЗАПИШИ ТАБЕЛА", font=("Arial", 10, "bold"), bg="#003399", fg="white", command=save_plate_image)
btn_print.grid(row=0, column=3, padx=20, pady=2)

# --- SPRITESHEET GENERATOR PANEL ---
frame_sprite = tk.LabelFrame(root, text=" Spritesheet Generator (За GameDev / 3D) ", font=("Arial", 9, "bold"), padx=10, pady=5)
frame_sprite.pack(fill="x", padx=20, pady=5)

tk.Label(frame_sprite, text="Общ брой:").grid(row=0, column=0, padx=5, pady=5)
entry_sprite_count = tk.Entry(frame_sprite, width=6, justify="center")
entry_sprite_count.insert(0, "16")
entry_sprite_count.grid(row=0, column=1, padx=5, pady=5)

tk.Label(frame_sprite, text="Колони:").grid(row=0, column=2, padx=5, pady=5)
entry_sprite_cols = tk.Entry(frame_sprite, width=6, justify="center")
entry_sprite_cols.insert(0, "4")
entry_sprite_cols.grid(row=0, column=3, padx=5, pady=5)

btn_gen_sprite = tk.Button(frame_sprite, text="🖼️ Генерирай Spritesheet", bg="#17a2b8", fg="white", font=("Arial", 10, "bold"), command=generate_spritesheet)
btn_gen_sprite.grid(row=0, column=4, padx=10, pady=5)

# Инициализиране на последния пресет
last_preset_file = load_config()
load_preset_from_file(last_preset_file)

update_preview()
root.mainloop()