# AllSave v0.1 — yerel geliştirme prototipi

Tek gönderi linkini tanıyan, uygun indirme motoruna yönlendiren bir FastAPI sunucusu ve mobil uyumlu basit web arayüzü. Yalnızca size ait veya indirme izniniz bulunan, erişim kısıtı olmayan medyalar için.

## Windows'ta başlatma
1. Python 3.11 veya daha yeni sürümünü python.org üzerinden yükle. Python Launcher (py) seçeneği açık olsun.
2. Depoyu Git ile klonla ve VS Code ile aç.
3. start-windows.bat dosyasını çalıştır. İnternet bağlantısı gerekir; Python paketleri kurulacaktır.
4. Tarayıcıda http://127.0.0.1:8765 açılır. Sayfa açılmazsa terminalde Uvicorn'un başladığını gördükten sonra yenile.
5. İzinli bir gönderi linkini yapıştır; platform algılanınca indirme iznini onaylayıp İndir'e bas.
6. Sunucuyu kapatmak için terminalde Ctrl+C.

FFmpeg ayrıca kurulursa ve PATH'e eklenirse yt-dlp'nin ayrı ses/video parçalarını birleştirmesi mümkün olur. FFmpeg otomatik kurulmuyor. Paketleri güncellemek için sanal ortamın Python yorumlayıcısıyla pip install -U yt-dlp gallery-dl çalıştır.

## API
- POST /api/detect JSON: {"url":"https://x.com/user/status/123"}. Platform, URL ve tahmini gönderi türü döner.
- POST /api/download JSON: {"url":"...","authorized":true}. Tek medya veya çoklu medya ZIP yanıtı. İzin kutusu bir kullanıcı beyanıdır; hak doğrulaması yapmaz.
- Her motor en çok 100 saniye çalışır. Çıktıda 30 medya ve 200 MiB sınırı vardır; bu bir çalışma anı disk kotası değildir. Aynı anda bir indirme işi çalışır.

## Durum
- Instagram gönderi/reel, TikTok video/foto/kısa link, Twitter/X status, Facebook video/reel/gönderi/foto/kısa link biçimleri tanınır.
- Link biçimini tanımak medyanın erişilebilir olduğunu göstermez. Post veya short türünün gerçek medya biçimi ancak motor çalıştığında belirlenir.
- Video için yt-dlp; fotoğraf için gallery-dl; karışık gönderilerde uygun motor sırası ve alternatif motor. Gerçek medya desteği henüz test edilmedi.
- Özel, giriş gerektiren, ücretli veya erişimi engellenen içeriklere erişim sağlama özelliği yoktur; hesap bilgisi/cookie istenmez. Hikâye, profil toplu indirme, kalite seçimi, MP3, uygulama mağazası paketleri, arka plan kuyruğu ve kalıcı depolama henüz yok.
- Yerel test sürümü: internete açma. Açık sunucuya geçmeden önce ağ izolasyonu/SSRF önlemleri (yönlendirme ve DNS kontrolleri dahil), işçi süreçlerinin disk/ağ kotaları, erişim yetkilendirmesi, istek limitleri, platform kuralları ve mağaza gereksinimleri değerlendirilmeli.
- Birim testleri sahte motor kullanır.

## Test
python -m unittest discover -s tests -v

Kaynaklar: https://github.com/yt-dlp/yt-dlp ve https://github.com/mikf/gallery-dl
