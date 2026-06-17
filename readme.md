📊 Shopee Affiliate Report Bot (Telegram)

Đây là một project cá nhân nhỏ mình viết để tự động hóa việc lấy báo cáo đơn hàng và hoa hồng từ Shopee Affiliate, sau đó gửi thông báo qua Telegram mỗi ngày.

🚀 Tính năng chính

Quản lý (Thêm/Xóa/Xem) danh sách nhiều tài khoản Shopee (bằng Cookie).

Thêm hàng loạt tài khoản tự động bằng file .txt.

Tự động cào dữ liệu đơn hàng theo các mốc: Hôm qua, 7 ngày, 30 ngày.

Đặt lịch tự động gửi báo cáo tổng kết hàng ngày qua Telegram.

Xem chi tiết từng đơn hàng phát sinh (Tên sản phẩm, hoa hồng).

🛠 Cài đặt và Sử dụng

1. Chuẩn bị môi trường

Yêu cầu máy cài đặt sẵn Python (phiên bản 3.x). Tải code về và cài đặt các thư viện cần thiết:

git clone [https://github.com/TENCUABAN/TEN-REPO-CUA-BAN.git](https://github.com/TENCUABAN/TEN-REPO-CUA-BAN.git)
cd TEN-REPO-CUA-BAN
pip install -r requirements.txt



2. Cấu hình Bot

Mở file shopee_bot_github.py và thay thế 2 biến sau ở đầu file bằng thông tin của bạn:

BOT_TOKEN: Lấy từ @BotFather trên Telegram.

CHAT_ID: ID tài khoản Telegram cá nhân hoặc ID của Group bạn muốn bot gửi tin nhắn vào.

3. Chạy Bot

Mở terminal/cmd và chạy lệnh:

python shopee_bot_github.py



Lưu ý: Bot nên được treo trên VPS 24/7 để tính năng hẹn giờ báo cáo hoạt động chính xác.

📂 Cấu trúc dữ liệu

Bot sẽ tự động tạo ra 2 file sau khi chạy để lưu trữ (đã được đưa vào .gitignore để bảo mật):

accounts.json: Lưu trữ tên và cookie của các tài khoản Shopee.

config.json: Lưu giờ hẹn gửi báo cáo hàng ngày.