import requests
import time
import schedule
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import threading
import json
import os
import re
from datetime import datetime, timedelta

# ==========================================
# PHẦN CẤU HÌNH BOT (THAY THÔNG TIN CỦA BẠN VÀO ĐÂY)
# ==========================================
BOT_TOKEN = "YOUR_BOT_TOKEN_HERE" # Thay token lấy từ BotFather vào
CHAT_ID = "YOUR_CHAT_ID_HERE"     # ID của bạn hoặc Group Telegram

# Tên các file để lưu trữ dữ liệu
ACCOUNTS_FILE = "accounts.json"
CONFIG_FILE = "config.json"

# Biến global để lưu thời gian chạy cuối cùng (tránh spam bot)
last_run_time = datetime.min

# Khởi tạo Bot
bot = telebot.TeleBot(BOT_TOKEN)

# ==========================================
# CÁC HÀM XỬ LÝ ĐỌC/GHI FILE JSON
# ==========================================
def load_accounts():
    # Hàm này dùng để đọc file danh sách tài khoản
    if os.path.exists(ACCOUNTS_FILE):
        try:
            with open(ACCOUNTS_FILE, "r", encoding="utf-8") as file:
                data = json.load(file)
                return data
        except Exception as e:
            print("Lỗi khi đọc file accounts:", e)
            return {}
    else:
        return {} # Trả về dict rỗng nếu chưa có file

def save_accounts(accounts_data):
    # Hàm này dùng để lưu tài khoản xuống file
    with open(ACCOUNTS_FILE, "w", encoding="utf-8") as file:
        json.dump(accounts_data, file, ensure_ascii=False, indent=4)

def load_config():
    # Đọc cấu hình giờ gửi báo cáo
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as file:
            return json.load(file)
    return {"report_time": "08:00"} # Giờ mặc định nếu chưa cài

def save_config(config_data):
    # Lưu cấu hình
    with open(CONFIG_FILE, "w", encoding="utf-8") as file:
        json.dump(config_data, file, indent=4)

# ==========================================
# CÁC HÀM XỬ LÝ LỊCH TRÌNH (SCHEDULE)
# ==========================================
def apply_schedule():
    # Xóa lịch cũ trước khi cài lịch mới
    schedule.clear()
    
    config = load_config()
    vn_time = config.get("report_time", "08:00")
    
    # Đổi giờ VN sang giờ UTC vì server (VPS) thường chạy giờ UTC
    try:
        gio, phut = vn_time.split(':')
        gio_utc = (int(gio) - 7) % 24
        utc_time_str = f"{gio_utc:02d}:{int(phut):02d}"
    except Exception as e:
        print("Lỗi đổi giờ:", e)
        utc_time_str = "01:00" # Mặc định
        vn_time = "08:00"
        
    schedule.every().day.at(utc_time_str).do(send_daily_report)
    print(f"⏰ Đã đặt lịch: {vn_time} giờ VN (tương đương {utc_time_str} giờ trên Server)")

def run_schedule():
    # Vòng lặp vô hạn để chạy lịch trình
    apply_schedule()
    while True:
        schedule.run_pending()
        time.sleep(30) # Ngủ 30s rồi kiểm tra lại

# ==========================================
# HÀM CÀO DỮ LIỆU TỪ API SHOPEE
# ==========================================
def get_shopee_data(start_days, end_days, cookie_string):
    # Hàm này gửi request lên Shopee để lấy đơn hàng
    api_url = "https://affiliate.shopee.vn/api/v3/report/list"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Cookie": cookie_string,
        "Referer": "https://affiliate.shopee.vn/report/order",
        "Accept": "application/json"
    }

    # Tính toán thời gian
    now = datetime.utcnow() + timedelta(hours=7)
    ngay_bat_dau = now - timedelta(days=start_days)
    ngay_ket_thuc = now - timedelta(days=end_days)
    
    # Set giờ về đầu ngày và cuối ngày
    start_timestamp = int(ngay_bat_dau.replace(hour=0, minute=0, second=0).timestamp())
    end_timestamp = int(ngay_ket_thuc.replace(hour=23, minute=59, second=59).timestamp())

    danh_sach_don_hang = []
    trang_hien_tai = 1

    # Dùng vòng lặp for thay vì while True cho an toàn, quét tối đa 50 trang
    for i in range(1, 50):
        params = {
            "page_size": 100,
            "page_num": trang_hien_tai,
            "time_type": 1, # 1 là thời gian phát sinh
            "purchase_time_s": start_timestamp,
            "purchase_time_e": end_timestamp,
            "version": 1
        }

        try:
            response = requests.get(api_url, params=params, headers=headers, timeout=15)
            data_json = response.json()
            
            # Kiểm tra xem cookie còn sống không
            if data_json.get('code') != 0 and data_json.get('code') is not None:
                return "COOKIE_DEAD"
                
            orders = data_json.get('data', {}).get('list')
            if orders is None or len(orders) == 0:
                break # Hết đơn thì thoát vòng lặp
                
            for don in orders:
                danh_sach_don_hang.append(don)
                
            if len(orders) < 100:
                break # Chuyển sang trang sau nếu chưa đủ 100 đơn
                
            trang_hien_tai = trang_hien_tai + 1
            time.sleep(0.5) # Nghỉ nửa giây tránh bị block
            
        except Exception as e:
            print("Lỗi khi request Shopee:", e)
            return "COOKIE_DEAD"

    return danh_sach_don_hang

def tinh_toan_thong_ke(orders_list):
    # Hàm phụ để tính tổng số đơn và tiền hoa hồng
    tong_don = len(orders_list)
    tong_hoa_hong = 0
    
    for order in orders_list:
        # Check nhiều trường hoa hồng khác nhau
        hoa_hong = 0
        if order.get('commission'):
            hoa_hong = order.get('commission')
        elif order.get('settled_commission'):
            hoa_hong = order.get('settled_commission')
        elif order.get('estimated_total_commission'):
            hoa_hong = order.get('estimated_total_commission')
        elif order.get('estimated_commission'):
            hoa_hong = order.get('estimated_commission')
            
        try:
            # Tiền trên shopee phải chia 100.000
            tong_hoa_hong = tong_hoa_hong + (float(hoa_hong) / 100000)
        except Exception as e:
            pass # Lỗi ép kiểu thì bỏ qua
            
    return tong_don, tong_hoa_hong

def lay_du_lieu_tung_tai_khoan(ten_tk, cookie):
    # Quét dữ liệu tuần tự (Không dùng multi-thread cho dễ hiểu)
    # 1. Lấy dữ liệu hôm qua
    data_1_ngay = get_shopee_data(1, 1, cookie)
    if data_1_ngay == "COOKIE_DEAD": 
        return {"name": ten_tk, "dead": True}

    # 2. Lấy dữ liệu các mốc khác
    data_2_ngay = get_shopee_data(2, 2, cookie)
    data_7_ngay = get_shopee_data(7, 1, cookie)
    data_14_ngay = get_shopee_data(14, 8, cookie)
    data_30_ngay = get_shopee_data(30, 1, cookie)

    # 3. Tính toán tiền
    don_1, tien_1 = tinh_toan_thong_ke(data_1_ngay)
    don_2, tien_2 = tinh_toan_thong_ke(data_2_ngay)
    don_7, tien_7 = tinh_toan_thong_ke(data_7_ngay)
    don_14, tien_14 = tinh_toan_thong_ke(data_14_ngay)
    don_30, tien_30 = tinh_toan_thong_ke(data_30_ngay)

    return {
        "name": ten_tk, 
        "dead": False,
        "hom_qua": (don_1, tien_1), 
        "hom_kia": (don_2, tien_2),
        "tuan_nay": (don_7, tien_7), 
        "tuan_truoc": (don_14, tien_14),
        "thang_nay": (don_30, tien_30)
    }

def tinh_phan_tram_tang_truong(hien_tai, truoc_do):
    # Hàm tính % tăng giảm so với hôm trước
    if truoc_do == 0:
        if hien_tai > 0:
            return "🟢 +100%"
        else:
            return "➖ 0%"
            
    phan_tram = ((hien_tai - truoc_do) / truoc_do) * 100
    if phan_tram > 0: 
        return f"🟢 +{phan_tram:.1f}%"
    elif phan_tram < 0: 
        return f"🔴 {phan_tram:.1f}%"
    else:
        return "➖ 0%"

# ==========================================
# HÀM XUẤT BÁO CÁO RA TELEGRAM
# ==========================================
def send_daily_report(message_obj=None):
    global last_run_time
    thoi_gian_hien_tai = datetime.now()
    
    # Xác định gửi vào đâu
    if message_obj is not None:
        chat_can_gui = message_obj.chat.id
    else:
        chat_can_gui = CHAT_ID

    # Chống spam nếu người dùng bấm bằng tay
    if message_obj is not None:
        khoang_cach = thoi_gian_hien_tai - last_run_time
        if khoang_cach < timedelta(hours=2):
            # Tính số phút còn lại phải đợi
            giay_con_lai = (timedelta(hours=2) - khoang_cach).total_seconds()
            phut_con_lai = int(giay_con_lai / 60)
            bot.send_message(chat_can_gui, f"⏳ Vui lòng đợi {phut_con_lai} phút nữa để tránh bị khóa cookie.")
            return
        bot.send_message(chat_can_gui, "⚡ Đang xử lý lấy dữ liệu từ Shopee, đợi chút nhé...")
    else:
        print("Đang tự động quét dữ liệu theo lịch...")

    last_run_time = thoi_gian_hien_tai

    danh_sach_tk = load_accounts()
    if len(danh_sach_tk) == 0:
        bot.send_message(chat_can_gui, "⚠️ Bạn chưa có tài khoản nào trong hệ thống.")
        return

    # Khởi tạo các biến tính tổng
    tong_don_1 = 0; tong_tien_1 = 0; tong_don_2 = 0; tong_tien_2 = 0
    tong_don_7 = 0; tong_tien_7 = 0; tong_don_14 = 0; tong_tien_14 = 0
    tong_don_30 = 0; tong_tien_30 = 0
    
    tai_khoan_chet = []
    text_chi_tiet = ""
    ban_phim_ao = InlineKeyboardMarkup()

    # Chạy vòng lặp quét từng tài khoản
    dem_so_thu_tu = 0
    for ten_tk, cookie in danh_sach_tk.items():
        data_tra_ve = lay_du_lieu_tung_tai_khoan(ten_tk, cookie)
        
        if data_tra_ve["dead"] == True:
            tai_khoan_chet.append(ten_tk)
            dem_so_thu_tu += 1
            continue
            
        # Cộng dồn số liệu
        tong_don_1 += data_tra_ve["hom_qua"][0]
        tong_tien_1 += data_tra_ve["hom_qua"][1]
        
        tong_don_2 += data_tra_ve["hom_kia"][0]
        tong_tien_2 += data_tra_ve["hom_kia"][1]
        
        tong_don_7 += data_tra_ve["tuan_nay"][0]
        tong_tien_7 += data_tra_ve["tuan_nay"][1]
        
        tong_don_14 += data_tra_ve["tuan_truoc"][0]
        tong_tien_14 += data_tra_ve["tuan_truoc"][1]
        
        tong_don_30 += data_tra_ve["thang_nay"][0]
        tong_tien_30 += data_tra_ve["thang_nay"][1]
        
        # Nối chuỗi văn bản cho từng acc
        text_chi_tiet += f"👤 <b>{ten_tk}</b>:\n"
        text_chi_tiet += f"  - Hôm qua: {data_tra_ve['hom_qua'][0]} đơn | {data_tra_ve['hom_qua'][1]:,.0f} đ\n"
        text_chi_tiet += f"  - Tuần này: {data_tra_ve['tuan_nay'][0]} đơn | {data_tra_ve['tuan_nay'][1]:,.0f} đ\n"
        text_chi_tiet += f"  - Tháng này: {data_tra_ve['thang_nay'][0]} đơn | {data_tra_ve['thang_nay'][1]:,.0f} đ\n\n"
        
        # Tạo nút bấm xem chi tiết đơn
        nut_bam = InlineKeyboardButton(f"🔎 Xem chi tiết: {ten_tk}", callback_data=f"detail_{dem_so_thu_tu}")
        ban_phim_ao.add(nut_bam)
        dem_so_thu_tu += 1

    # Tạo ngày tháng hiển thị
    hom_nay_str = (datetime.utcnow() + timedelta(hours=7)).strftime('%d/%m/%Y')
    
    # Tính toán tăng giảm
    tang_truong_1_ngay = tinh_phan_tram_tang_truong(tong_tien_1, tong_tien_2)
    tang_truong_7_ngay = tinh_phan_tram_tang_truong(tong_tien_7, tong_tien_14)

    # Ghép văn bản tổng
    so_tk_song = len(danh_sach_tk) - len(tai_khoan_chet)
    noi_dung_gui = f"📊 <b>BÁO CÁO SHOPEE ({so_tk_song}/{len(danh_sach_tk)} TK)</b>\n📅 Ngày: {hom_nay_str}\n\n"
    
    if len(tai_khoan_chet) > 0:
        noi_dung_gui += f"⚠️ <b>CÓ TÀI KHOẢN DIE COOKIE:</b>\n<i>{', '.join(tai_khoan_chet)}</i>\n\n"
        
    noi_dung_gui += f"📌 <b>Hôm qua:</b>\n- Tổng đơn: {tong_don_1}\n- Tổng tiền: {tong_tien_1:,.0f} đ ({tang_truong_1_ngay})\n\n"
    noi_dung_gui += f"📌 <b>7 Ngày qua:</b>\n- Tổng đơn: {tong_don_7}\n- Tổng tiền: {tong_tien_7:,.0f} đ ({tang_truong_7_ngay})\n\n"
    noi_dung_gui += f"📌 <b>30 Ngày qua:</b>\n- Tổng đơn: {tong_don_30}\n- Tổng tiền: {tong_tien_30:,.0f} đ\n\n"
    noi_dung_gui += f"📝 <b>CHI TIẾT TỪNG TÀI KHOẢN:</b>\n{text_chi_tiet}"

    try:
        bot.send_message(chat_can_gui, noi_dung_gui, parse_mode="HTML", reply_markup=ban_phim_ao)
    except Exception as e:
        print("Có lỗi xảy ra khi gửi tin nhắn Telegram:", e)


# ==========================================
# CÁC LỆNH TƯƠNG TÁC BOT CƠ BẢN
# ==========================================

@bot.message_handler(commands=['settime'])
def set_report_time(message):
    if str(message.chat.id) != CHAT_ID: 
        return
        
    try:
        # Tách chữ từ tin nhắn, ví dụ "/settime 08:00"
        chuoi_tin_nhan = message.text.split()
        gio_moi = chuoi_tin_nhan[1]
        
        # Kiểm tra xem có đúng format giờ phút không
        datetime.strptime(gio_moi, '%H:%M')
        
        config_hien_tai = load_config()
        config_hien_tai['report_time'] = gio_moi
        save_config(config_hien_tai)
        
        # Cập nhật lại lịch
        apply_schedule()
        bot.reply_to(message, f"✅ Đã set giờ thành công: {gio_moi} (Giờ VN)")
    except Exception as e:
        bot.reply_to(message, "⚠️ Bạn nhập sai cú pháp rồi. Hãy nhập: /settime HH:MM (VD: /settime 07:30)")


@bot.message_handler(commands=['menu', 'start'])
def show_menu(message):
    if str(message.chat.id) != CHAT_ID: 
        return
        
    config = load_config()
    gio_hien_tai = config.get("report_time", "08:00")
    
    ban_phim_menu = InlineKeyboardMarkup()
    ban_phim_menu.add(InlineKeyboardButton("📊 Chạy Báo Cáo Ngay", callback_data="run_report"))
    ban_phim_menu.add(InlineKeyboardButton("📋 Xem Các Tài Khoản", callback_data="list_acc"))
    ban_phim_menu.add(InlineKeyboardButton("🗑 Xóa Tài Khoản", callback_data="del_acc_menu"))
    ban_phim_menu.add(InlineKeyboardButton("🧨 Xóa Tất Cả", callback_data="confirm_del_all"))
    
    loi_chao = (
        "🛠 <b>MENU ĐIỀU KHIỂN</b>\n\n"
        f"⏰ <i>Giờ tự động gửi: {gio_hien_tai} (Giờ VN)</i>\n"
        "Đổi giờ bằng lệnh: /settime HH:MM\n\n"
        "Chọn tính năng bên dưới:"
    )
    bot.reply_to(message, loi_chao, reply_markup=ban_phim_menu, parse_mode="HTML")


# ==========================================
# XỬ LÝ KHI NGƯỜI DÙNG BẤM NÚT TRÊN MENU
# ==========================================
@bot.callback_query_handler(func=lambda call: True)
def xu_ly_bam_nut(call):
    # Trả lời callback để Telegram không hiện icon loading quay quay
    bot.answer_callback_query(call.id)
    
    # 1. Nút chạy báo cáo
    if call.data == 'run_report':
        send_daily_report(call.message)
        
    # 2. Nút xem danh sách
    elif call.data == 'list_acc':
        danh_sach = load_accounts()
        if len(danh_sach) == 0:
            bot.send_message(call.message.chat.id, "📭 Chưa có tài khoản nào.")
        else:
            chuoi_hien_thi = "📋 <b>DANH SÁCH:</b>\n"
            for ten in danh_sach.keys():
                chuoi_hien_thi = chuoi_hien_thi + f"- {ten}\n"
            bot.send_message(call.message.chat.id, chuoi_hien_thi, parse_mode="HTML")
            
    # 3. Nút hiện menu xóa
    elif call.data == 'del_acc_menu':
        danh_sach = load_accounts()
        if len(danh_sach) == 0:
            bot.send_message(call.message.chat.id, "📭 Không có tài khoản để xóa.")
        else:
            phim_xoa = InlineKeyboardMarkup()
            dem = 0
            for ten in danh_sach.keys():
                phim_xoa.add(InlineKeyboardButton(f"❌ Xóa: {ten}", callback_data=f"delacc_{dem}"))
                dem = dem + 1
            bot.send_message(call.message.chat.id, "Chọn tài khoản bạn muốn xóa:", reply_markup=phim_xoa)

    # 4. Xác nhận xóa tất cả
    elif call.data == 'confirm_del_all':
        phim_xac_nhan = InlineKeyboardMarkup()
        phim_xac_nhan.add(InlineKeyboardButton("✅ Có, Xóa Hết", callback_data="do_del_all"))
        phim_xac_nhan.add(InlineKeyboardButton("❌ Không Xóa", callback_data="cancel_del_all"))
        bot.send_message(call.message.chat.id, "⚠️ Bạn có chắc muốn xóa TẤT CẢ?", reply_markup=phim_xac_nhan)

    # 5. Xóa hết thật
    elif call.data == 'do_del_all':
        save_accounts({}) # Ghi đè dict rỗng
        bot.send_message(call.message.chat.id, "✅ Đã xóa trắng danh sách!")
        
    # 6. Hủy xóa hết
    elif call.data == 'cancel_del_all':
        bot.send_message(call.message.chat.id, "Đã hủy thao tác xóa.")
        
    # 7. Xử lý nút xóa từng cái (vì data có dạng delacc_0, delacc_1...)
    elif call.data.startswith('delacc_'):
        vi_tri = int(call.data.split('_')[1])
        danh_sach = load_accounts()
        danh_sach_key = list(danh_sach.keys())
        
        if vi_tri < len(danh_sach_key):
            ten_can_xoa = danh_sach_key[vi_tri]
            del danh_sach[ten_can_xoa]
            save_accounts(danh_sach)
            bot.send_message(call.message.chat.id, f"✅ Đã xóa: {ten_can_xoa}")
            
    # 8. Xem chi tiết đơn
    elif call.data.startswith('detail_'):
        vi_tri = int(call.data.split('_')[1])
        danh_sach = load_accounts()
        danh_sach_key = list(danh_sach.keys())
        
        if vi_tri < len(danh_sach_key):
            ten_tk = danh_sach_key[vi_tri]
            cookie_tk = danh_sach[ten_tk]
            
            # Quét data hôm qua
            don_hang = get_shopee_data(1, 1, cookie_tk)
            if don_hang == "COOKIE_DEAD":
                bot.send_message(call.message.chat.id, f"⚠️ Cookie của {ten_tk} đã hỏng.")
            elif len(don_hang) == 0:
                bot.send_message(call.message.chat.id, f"📭 {ten_tk} không có đơn nào hôm qua.")
            else:
                noi_dung = f"🔥 <b>CHI TIẾT {ten_tk}</b>\n\n"
                
                # Chỉ lấy 20 đơn đầu tiên in ra thôi
                gioi_han = 20
                if len(don_hang) < 20:
                    gioi_han = len(don_hang)
                    
                for i in range(gioi_han):
                    don = don_hang[i]
                    ten_sp = "Sản phẩm không xác định"
                    
                    try:
                        # Đi sâu vào json để lấy tên sản phẩm
                        ten_sp = don['orders'][0]['items'][0]['item_name']
                    except Exception as e:
                        pass
                        
                    ten_sp_ngan = ten_sp[:30] + "..." # Cắt ngắn nếu dài quá
                    
                    # Tính hoa hồng cho đơn này
                    hoa_hong = 0
                    if don.get('commission'):
                        hoa_hong = don.get('commission')
                    elif don.get('estimated_total_commission'):
                        hoa_hong = don.get('estimated_total_commission')
                        
                    try:
                        hoa_hong_tien = float(hoa_hong) / 100000
                    except:
                        hoa_hong_tien = 0
                        
                    noi_dung = noi_dung + f"{i+1}. {ten_sp_ngan}\n   => {hoa_hong_tien:,.0f} đ\n"
                    
                if len(don_hang) > 20:
                    noi_dung = noi_dung + f"\n... và {len(don_hang) - 20} đơn khác nữa."
                    
                bot.send_message(call.message.chat.id, noi_dung, parse_mode="HTML")


# ==========================================
# CÁC LỆNH KHÁC & THÊM TÀI KHOẢN BẰNG FILE TXT
# ==========================================
@bot.message_handler(commands=['delall'])
def lenh_xoa_tat_ca(message):
    if str(message.chat.id) == CHAT_ID:
        save_accounts({})
        bot.reply_to(message, "✅ Đã xóa toàn bộ tài khoản!")

@bot.message_handler(content_types=['document'])
def nhan_file_txt(message):
    if str(message.chat.id) != CHAT_ID: 
        return
        
    try:
        # Lấy thông tin file
        thong_tin_file = bot.get_file(message.document.file_id)
        if thong_tin_file.file_path.endswith('.txt') == False:
            bot.reply_to(message, "⚠️ Xin lỗi, Bot chỉ đọc file .txt thôi nhé.")
            return

        # Tải file về và đọc
        file_tai_ve = bot.download_file(thong_tin_file.file_path)
        chuoi_noi_dung = file_tai_ve.decode('utf-8')
        cac_dong = chuoi_noi_dung.splitlines()

        danh_sach = load_accounts()
        so_luong_them = 0
        
        for dong in cac_dong:
            dong_chuan = dong.strip()
            if dong_chuan == "":
                continue # Bỏ qua dòng trống

            # Xử lý định dạng Name|Cookie
            if '|' in dong_chuan:
                chia_ra = dong_chuan.split('|', 1)
                ten = chia_ra[0].strip()
                cookie = chia_ra[1].strip()
            else:
                # Nếu chỉ gửi cookie không có tên
                cookie = dong_chuan
                # Cố gắng tìm ID trong cookie
                tim_id = re.search(r'SPC_U=(\d+)', cookie)
                if tim_id:
                    ten = "ID_" + tim_id.group(1)
                else:
                    ten = "TK_ChuaBietTen_" + str(so_luong_them)

            danh_sach[ten] = cookie
            so_luong_them = so_luong_them + 1

        if so_luong_them > 0:
            save_accounts(danh_sach)
            bot.reply_to(message, f"✅ Thành công! Đã cập nhật {so_luong_them} tài khoản.")
        else:
            bot.reply_to(message, "⚠️ File rỗng hoặc không đúng định dạng.")
            
    except Exception as e:
        bot.reply_to(message, f"❌ Có lỗi xảy ra: {e}")


# ==========================================
# KHỞI CHẠY BOT
# ==========================================
if __name__ == "__main__":
    print("🚀 Tool báo cáo bắt đầu chạy...")
    
    # Bật 1 luồng phụ để chạy lịch trình hẹn giờ
    luong_lich_trinh = threading.Thread(target=run_schedule)
    luong_lich_trinh.daemon = True
    luong_lich_trinh.start()
    
    # Cho bot online liên tục
    bot.infinity_polling()