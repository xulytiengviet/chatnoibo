# Chat Nội Bộ 0.1 — LAN hub pilot

Long Ngo · Windows / macOS / Linux browser. Python 3.11+, không cần thư viện bên ngoài cho máy chủ. Desktop launcher cần Tkinter và Google Chrome chính thức.

## Chạy thử trên một máy
PowerShell:
```powershell
$env:CHAT_USERS='{"admin":"REPLACE_WITH_RANDOM_TOKEN_1","nv01":"REPLACE_WITH_RANDOM_TOKEN_2"}'
$env:CHAT_ADMIN='admin'
python server.py
```
macOS/Linux:
```sh
export CHAT_USERS='{"admin":"REPLACE_WITH_RANDOM_TOKEN_1","nv01":"REPLACE_WITH_RANDOM_TOKEN_2"}'
export CHAT_ADMIN=admin
python3 server.py
```
**Thay từng token mẫu bằng giá trị ngẫu nhiên khác nhau**, tạo bằng `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Mở http://127.0.0.1:8765. Dùng hai hồ sơ trình duyệt khác nhau để đăng nhập hai người. `python desktop.py` mở bộ khởi chạy desktop.

## LAN thật
Đặt CHAT_HOST=0.0.0.0, CHAT_PORT=8765, CHAT_CIDRS=192.168.1.0/24,127.0.0.0/8 (thay subnet đúng), CHAT_CERT và CHAT_KEY là đường dẫn TLS hợp lệ. Cấp chứng chỉ có SAN khớp tên DNS/IP máy chủ, phân phối CA tin cậy cho client. Không bỏ qua lỗi TLS. Giới hạn firewall vào subnet nội bộ, không forward port Internet, không đặt sau reverse proxy nếu chưa có xử lý trusted proxy. Dashboard admin chỉnh CIDR có hiệu lực ở backend; không tự khóa IP hiện tại. Token cá nhân do admin cấp riêng, không dùng chung.

## DeepSeek
Dashboard cấu hình base URL tương thích OpenAI và model. Máy chủ đọc DEEPSEEK_API_KEY từ biến môi trường; không trả key về client. Có thể cấu hình local loopback HTTP hoặc HTTPS nội bộ; URL cloud chỉ khi quản trị cho phép dữ liệu ra ngoài. Không tự gửi chat/file/Zalo cho AI. Chỉ prompt nhập ở tab DeepSeek được gửi. Cần hạn mức, ACL riêng và audit trước production.

## Tính năng pilot
- Chat LAN riêng, phòng chung LAN, lịch sử SQLite, thông báo browser nếu được cấp phép, chặn người dùng, công tắc LAN.
- Chọn nhiều file/thư mục, yêu cầu nhận/từ chối, tải lên từng khối 4 MiB có SHA-256, offset lưu bền, gửi tiếp thủ công nếu nguồn không đổi. Máy chủ tính hash toàn file khi hoàn tất; chưa xác minh hash tự động phía nhận. Tải file theo từng file, chưa tự dựng lại cây thư mục, chưa có lựa chọn ghi đè, chưa có resume download. Trần thiết kế 1 TiB/file, chưa benchmark.
- Zalo Web chính thức, mỗi hồ sơ Chrome riêng trên Windows/macOS. Không nhúng, không UI Automation, không đọc cookie, không tự đăng nhập, không sửa Zalo. Đăng nhập QR do Zalo quản lý; đồng thời tùy Zalo. Không cam kết nhiều Zalo PC native.
- Android/iPhone có thể mở web qua URL HTTPS nội bộ và đăng nhập, chưa có app Android tự đồng bộ hoặc QR ghép đôi.
- Chat Internet / phòng Internet tắt cứng: chưa có E2EE, không mở relay.
- Danh sách tài khoản do quản trị cấp, không phải discovery thiết bị hoặc online presence.

## Giới hạn bảo mật và kiến trúc
Đây là hub tập trung TLS, không phải P2P. Máy chủ đọc được chat và file. SQLite và file lưu cục bộ chưa mã hóa tại rest. Không dùng dữ liệu nhạy cảm trước kiểm toán. Cần quota/dọn dữ liệu, giới hạn đồng thời, retry tự động, xác thực nguồn file qua restart, backup, khóa phiên, kiểm thử tải và chống DoS. Chưa có PIN ghép đôi, mDNS, tray/startup, E2EE hoặc installer. API AI chỉ admin cấu hình; admin là trust boundary. Phải kiểm tra chính sách dữ liệu cloud. Không chuyển đổi nhị phân qua CVNSS4.0.

## Kế hoạch
0.2: discovery mDNS, QR một lần + PIN, ứng dụng desktop/tray, quota và hash đầu cuối.
0.3: truyền P2P TLS/QUIC, manifest thư mục, resume hai chiều, Android sync.
0.4: Internet relay tối đa 100 MB/file, mã hóa đầu cuối xác thực khóa, block, phòng chung opt-in độc lập; không phát hành trước kiểm toán.
1.0: CI Windows/macOS/Android, ký installer, benchmark 100 GB, threat model, SOP vận hành.

Tham khảo mô tả TNC và tài liệu Zaloo v0.3.3 (Sudo Software, MIT). ZIP được cung cấp không có src/res; không tái sử dụng mã thực thi. Không liên kết với Zalo/VNG. Mã mới: MIT.
