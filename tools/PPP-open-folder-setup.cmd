@echo off
chcp 65001 >nul
echo ============================================================
echo  PPP - ติดตั้งปุ่ม "เปิดโฟลเดอร์" ให้ PPP.CNC / PPP.Mass
echo  (ทำครั้งเดียวต่อเครื่อง ไม่ต้องใช้สิทธิ์ผู้ดูแลระบบ)
echo ============================================================
set "D=%LOCALAPPDATA%\PPP"
if not exist "%D%" mkdir "%D%"
powershell -NoProfile -Command "[IO.File]::WriteAllBytes($env:LOCALAPPDATA + '\PPP\open-folder.ps1', [Convert]::FromBase64String('77u/IyBQUFAgb3Blbi1mb2xkZXIgaGVscGVyICjguJ7guLTguJ7guLHguJLguJnguJ7guIfguKjguYzguIHguLLguKPguIrguYjguLLguIcpOiBvcGVucyB0aGUgRG93bmxvYWRzIGZvbGRlciBpbiBFeHBsb3JlciBhbmQgc2VsZWN0cyBhIGZpbGUuCiMgQ2FsbGVkIGJ5IHRoZSBwcHBmb2xkZXI6IGxpbmsgZnJvbSBQUFAuQ05DIC8gUFBQLk1hc3MuIE9ubHkgYSBiYXJlIGZpbGUgbmFtZSBpcyBhY2NlcHRlZC4KcGFyYW0oW3N0cmluZ10kdSkKJG4gPSAkdSAtcmVwbGFjZSAnXnBwcGZvbGRlcjooLy8pPycsICcnCnRyeSB7ICRuID0gW3VyaV06OlVuZXNjYXBlRGF0YVN0cmluZygkbikuVHJpbSgpLlRyaW1FbmQoJy8nKSB9IGNhdGNoIHsgJG4gPSAnJyB9CiRkbCA9IChOZXctT2JqZWN0IC1Db21PYmplY3QgU2hlbGwuQXBwbGljYXRpb24pLk5hbWVTcGFjZSgnc2hlbGw6RG93bmxvYWRzJykuU2VsZi5QYXRoCmlmICgtbm90ICRkbCkgeyAkZGwgPSBKb2luLVBhdGggJGVudjpVU0VSUFJPRklMRSAnRG93bmxvYWRzJyB9CiRvayA9ICRuIC1hbmQgKCRuLkxlbmd0aCAtbHQgMjAwKSAtYW5kICgkbiAtbm90bWF0Y2ggJ1tcXC86Kj8iPD58XScpIC1hbmQgKCRuIC1ub3RtYXRjaCAnXC5cLicpCmlmICgkb2spIHsKICAkcCA9IEpvaW4tUGF0aCAkZGwgJG4KICBpZiAoLW5vdCAoVGVzdC1QYXRoIC1MaXRlcmFsUGF0aCAkcCkpIHsKICAgICMgdGhlIGJyb3dzZXIgbWF5IGhhdmUgc2F2ZWQgaXQgYXMgIm5hbWUgKDEpLmV4dCI6IHRha2UgdGhlIG5ld2VzdCBtYXRjaAogICAgJGIgPSBbSU8uUGF0aF06OkdldEZpbGVOYW1lV2l0aG91dEV4dGVuc2lvbigkbik7ICRlID0gW0lPLlBhdGhdOjpHZXRFeHRlbnNpb24oJG4pCiAgICAkbSA9IEdldC1DaGlsZEl0ZW0gLUxpdGVyYWxQYXRoICRkbCAtRmlsZSB8IFdoZXJlLU9iamVjdCB7ICRfLk5hbWUuU3RhcnRzV2l0aCgkYikgLWFuZCAkXy5FeHRlbnNpb24gLWVxICRlIH0gfCBTb3J0LU9iamVjdCBMYXN0V3JpdGVUaW1lIC1EZXNjZW5kaW5nIHwgU2VsZWN0LU9iamVjdCAtRmlyc3QgMQogICAgaWYgKCRtKSB7ICRwID0gJG0uRnVsbE5hbWUgfQogIH0KICBpZiAoVGVzdC1QYXRoIC1MaXRlcmFsUGF0aCAkcCkgeyBTdGFydC1Qcm9jZXNzIGV4cGxvcmVyLmV4ZSAoJy9zZWxlY3QsIicgKyAkcCArICciJyk7IGV4aXQgfQp9ClN0YXJ0LVByb2Nlc3MgZXhwbG9yZXIuZXhlICgnIicgKyAkZGwgKyAnIicpCg=='))"
reg add "HKCU\Software\Classes\pppfolder" /ve /d "URL:PPP open folder" /f >nul
reg add "HKCU\Software\Classes\pppfolder" /v "URL Protocol" /d "" /f >nul
reg add "HKCU\Software\Classes\pppfolder\shell\open\command" /ve /d "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File \"%D%\open-folder.ps1\" \"%%1\"" /f >nul
echo.
echo  ติดตั้งเสร็จแล้ว - กลับไปที่แอพพลิเคชั่นแล้วกด "เปิดโฟลเดอร์" ได้เลย
echo  (ครั้งแรก Chrome / Edge จะถามว่าเปิด pppfolder ไหม ให้ติ๊ก "อนุญาตเสมอ" แล้วกดเปิด)
echo.
echo  ถ้าต้องการถอนการติดตั้ง: reg delete "HKCU\Software\Classes\pppfolder" /f
echo.
pause
