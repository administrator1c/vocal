# LUNARIS AI STEM SPLITTER V1.0

Web Flask + HTML responsive, FFmpeg, Demucs 4.0.1, DrumSep; Docker cho Render. Không cần database hoặc API key AI. Model tải từ máy chủ công khai trong lần chạy đầu. Chỉ tải audio bạn có quyền xử lý.

## AI trên Render (khuyến nghị 4 GB RAM hoặc hơn)
1. Giải nén ZIP, upload toàn bộ file và thư mục bên trong lên repository GitHub, giữ Dockerfile, render.yaml, templates/index.html ở gốc.
2. Render Dashboard → New → Web Service → kết nối repository → Runtime Docker → Dockerfile Path `./Dockerfile`. Build/Start Command để mặc định. Health Check Path `/health`.
3. Chọn 2 CPU / 4 GB (`pro` hoặc `2c-4g`) trở lên. Đây là gói trả phí, kiểm tra giá trước khi xác nhận. Có thể dùng New → Blueprint với render.yaml (mặc định trả phí), không cần cả hai cách.
4. Environment: `APP_PASSWORD` đặt mã bí mật của bạn để hạn chế người lạ tạo job; `STEM_MODE=ai`, `MAX_SECONDS=180`. Mở URL Render sau khi deploy.
5. Upload audio, bấm tách, chờ tiến độ từng bước; nghe WAV hoặc tải ZIP. Lần đầu phải tải trọng số. Nếu OOM, nâng RAM hoặc dùng đoạn ngắn. Nếu DrumSep tải lỗi, kết quả sẽ ghi rõ lớp nào là DSP thay vì AI. Kiểm tra Logs.

## Render Free (không chạy AI, chỉ DSP)
Tạo Web Service thủ công, Runtime Docker, Dockerfile Path `./Dockerfile.free`, Instance Free, Health `/health`; `STEM_MODE=lite`, `MAX_SECONDS=90`, đặt `APP_PASSWORD`. Không dùng Blueprint vì mặc định gói trả phí. Free chỉ xuất lớp lọc gần đúng: vocal center, side instrumental, bass, kick, hihat, clap, melody, pluck. Không phải stem sạch hoặc AI. Free có 512 MB RAM, 0.1 CPU và tự ngủ/khởi động lại; file không tồn tại vĩnh viễn.

## Chạy local (Docker)
```
docker build -t lunaris-ai .
docker run --rm -p 10000:10000 -e APP_PASSWORD=my-local-password lunaris-ai
```
Mở http://localhost:10000. Với DSP: `docker build -f Dockerfile.free -t lunaris-free .` rồi `docker run --rm -p 10000:10000 lunaris-free`.

## Chi tiết kỹ thuật / giới hạn
- Demucs htdemucs_6s: vocals, drums, bass, piano (experimental), guitar, other. Instrumental = tổng 5 stem không vocal, limiter bảo vệ đỉnh.
- DrumSep 49469ca8: kick, snare, cymbals, toms; tải checkpoint từ Google Drive theo upstream. Nếu thiếu model hoặc lỗi, dùng bộ lọc trên stem drums và đánh dấu DSP.
- Hi-hat/clap/melody/pluck: lọc tần số từ stem phù hợp, không có model riêng; có thể lẫn âm và không sạch tuyệt đối. Stem phụ chồng lấp, không cộng toàn bộ để reconstruct.
- Output WAV 44.1 kHz stereo 16-bit; ZIP chứa manifest ghi rõ AI/DSP. Giới hạn upload 50 MB, thời lượng 180s AI / 90s Free. 1 job thực thi + 1 job chờ, tối đa 12 job lưu trong RAM; kết quả dọn sau khoảng 1 giờ. Job ID là bearer link ngẫu nhiên, không chia sẻ nếu riêng tư. Không có tài khoản người dùng hay lưu trữ bền vững. Không dùng nhiều Gunicorn worker. Render restart làm mất job. Dành cho cá nhân, không phải dịch vụ public production.
- Tiến độ theo giai đoạn, không phải phần trăm suy luận chính xác. AI CPU có thể mất nhiều phút. Chưa benchmark inference trên Render. Model tải lúc xử lý đầu tiên, phụ thuộc mạng upstream.
- Upstream: https://github.com/facebookresearch/demucs và https://github.com/inagoy/drumsep ; Render https://render.com/docs/compute-plans và https://render.com/docs/free . Kiểm tra giấy phép trọng số trước khi thương mại hóa.
