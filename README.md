# AllSave v0.11.1 — PC ve mobil prototipleri

Tek gönderi linkini tanıyan, uygun indirme motoruna yönlendiren bir FastAPI sunucusu ve mobil uyumlu basit web arayüzü. Yalnızca size ait veya indirme izniniz bulunan, erişim kısıtı olmayan medyalar için.

## Hızlı başlangıç

- **Windows** için Python 3.11+, FFmpeg ve FFprobe gerekli. `start-creator.bat` ile iki modu aç. İlk kurulumda internet gerekir. Sonraki açılışlarda paketler mevcutsa kurulum tekrarlanmaz. İndirme motorlarını güncellemek için `update-engines.bat` kullan.
- **iPhone** için [Expo prototipinin kurulumuna](mobile/README.md) bak. İzinli bir gönderinin sayfasında desteklenen medya dosyası varsa **İndir** ile telefona alabilirsin. Saklamak için **Fotoğraflar’a kaydet** veya **Dosyalar’a kaydet veya paylaş** seçeneğini kullan. Giriş isteyen ya da doğrudan medya sağlamayan gönderiler desteklenmez. Kırpma ve ses çıkarma PC sürümünde.
- Sunucuyu yalnızca kendi bilgisayarında çalıştır. Uygulama tarayıcı oturumu boyunca dosyaları yerel geçici klasörde tutar. Hazırlanan her oturum en fazla 15 dakika geçerlidir. Etkin dosya aktarımlarının tamamlanması beklenir.

## v0.11.1 yenilikleri

- Standart ve üretici modlarında bağlantıdan medya alırken **İptal et** düğmesi kullanılabilir. Bağlantı hatası kesinleşince aynı istek ikinci indirme motoruyla tekrarlanmaz.
- Tarayıcıdan başlatılan indirmelerde 18 saniyede ilk veri gelmezse veya aktarım başladıktan sonra 45 saniye boyunca dosya boyutu değişmezse işlem durdurulur. Büyük dosyalar ilerleme sürdükçe genel süre sınırına kadar indirilebilir.
- X bağlantısında `/video/2` gibi bir seçim varsa otomatik olarak o video istenir. Tüm gönderi için **Format ve kalite** menüsünden **Tüm medya** seçilebilir.
- `start-creator.bat` ile açılışta 8766 portu doluysa uygulama başka bir boş yerel port seçer ve yeni sekmeyi açar.

## v0.11.0 yenilikleri

- Standart modda video ön izleme, seçilen dosyaların toplam boyutu ve işlem aşamaları. Yüzde ve tahmini kalan süre yalnızca motor veri sağladığında gösterilir.
- Üretici modunda zaman aralığıyla video ön izleme, sessiz video uyarısı ve kullanıcı adı ile açıklamayı elle düzenleme. Kaynak video, aynı oturum içindeki her dışa aktarmada tekrar kopyalanmaz.
- Tarayıcıyla uyumsuz video için geçici MP4 ön izleme hazırlanır. Kırpma ve ses çıkarma orijinal kaynaktan yapılır. Tam uzunluktaki uyumlu H.264/AAC videolar ve AAC → M4A akışları yeniden kodlanmadan aktarılabilir. Kısmi kırpma için kare hassasiyetini korumak amacıyla video yeniden kodlanır.
- Mobilde tek seferde en fazla 30 görsel veya video Fotoğraflar’dan alınabilir. İçerik üreticisi modunda ön izlemedeki video karesi JPG olarak listeye eklenebilir. Liste kalıcı değildir.
- Testler için `python -m pip install -r requirements-dev.txt`, ardından `python -m unittest discover -s tests -v`, `python -m unittest discover -s creator_tests -v` ve `node --test creator_tests/mobile.test.js creator_tests/progress_ui.test.js` komutlarını çalıştır. FFmpeg ve FFprobe kurulu değilse medya testleri atlanır.

## Mobil uygulama — pano ve paylaşım
- Uygulama açılışında, ön plana dönüşünde veya arka planda pano okunmaz. Pano yoklaması ve otomatik yapıştırma yoktur.
- iOS 16+ için sistemin UIPasteControl bileşeni veya metin alanının yerleşik Yapıştır eylemi kullanılır. Kullanıcının doğrudan yapıştırma eylemiyle sistem onay penceresini tetiklememek hedeflenir; UIPasteboard.general.string ile otomatik okuma yapılmaz.
- iOS Share Extension ve Android paylaşım hedefi ile desteklenen tekil gönderi URL'leri doğrudan alınabilecek. Yalnızca kullanıcının paylaştığı içerik işlenir.
- Paylaşım/yapıştırma ile alınan URL normal doğrulama akışına girer. İndirme ancak kullanıcının eylemiyle başlar.
- Kabul testleri: ilk açılış ve tekrar açılışta pano izni yok; başka uygulamadan link kopyalama sonrası sistem Yapıştır eylemi; paylaşım menüsünden link alma; geçersiz link reddi. iPhone üzerinde gerçek cihaz testi yapılmadan tamamlandı sayılmaz.
- Apple dokümantasyonu: https://developer.apple.com/documentation/uikit/uipastecontrol ve https://developer.apple.com/library/archive/documentation/General/Conceptual/ExtensibilityPG/Share.html

## Birleşik PC test sürümü
`start-creator.bat` ile http://127.0.0.1:8766 üzerinde iki mod açılır. Standart kullanıcı video/fotoğraf indirme arayüzüne, İçerik üretici video, ses ve kapak araçlarına gider. CR, kullanıcı adı ve açıklama kopyalama yalnızca içerik üretici arayüzündedir. X video içe aktarma standart açık medya motorunu ve yt-dlp alternatifini kullanır. Ayrıntılar ve yerel sınırlamalar: [CREATOR-PC.md](CREATOR-PC.md). Aşağıdaki 8765 başlatma komutu yalnızca eski bağımsız indirme prototipi içindir.

## Eski bağımsız indirme sürümünü başlatma
1. Python 3.11 veya daha yeni sürümünü python.org üzerinden yükle. Python Launcher (py) seçeneği açık olsun.
2. Depoyu Git ile klonla ve VS Code ile aç.
3. start-windows.bat dosyasını çalıştır. İnternet bağlantısı gerekir; Python paketleri kurulacaktır.
4. Tarayıcıda http://127.0.0.1:8765 açılır. Sayfa açılmazsa terminalde Uvicorn'un başladığını gördükten sonra yenile.
5. İzinli bir gönderi linkini yapıştır; platform algılanınca İndir’e bas. Bu işlemle indirme hakkını veya iznini beyan etmiş olursun.
6. Sunucuyu kapatmak için terminalde Ctrl+C.

FFmpeg ayrıca kurulursa ve PATH'e eklenirse yt-dlp'nin ayrı ses/video parçalarını birleştirmesi mümkün olur. FFmpeg otomatik kurulmuyor. Paketleri güncellemek için sanal ortamın Python yorumlayıcısıyla pip install -U "yt-dlp[default]" gallery-dl çalıştır.

## v0.10.3 Otomatik video seçimi
- Video olarak algılanan bağlantılarda Video modu otomatik seçilir; kalite açılır ve varsayılan En iyi mevcut olur. Fotoğraf ve türü belirsiz gönderilerde Tüm medya korunur. MP3 menü seçeneği şimdilik kapalıdır; API geriye uyumluluk için değişmez.
- Video/Best modunda mevcut herkese açık Reel yedek motoru korunur. Diğer kalite seçenekleri mevcut çözünürlük üst sınırlarıdır; dinamik kaynak kalite listesi henüz yoktur.

## v0.10.2 Atıf biçimi
- Kullanıcıya gösterilen atıf metni `cr : @kullanıcı (platform user)` oldu. API uyumluluğu için mevcut `via` alan adı korundu; indirme motorları değişmedi.

## v0.10.1 Reels kullanıcı adı
- Reels ön izlemesi başarılı olup gerçek kullanıcı adı eksikse yalnızca aynı herkese açık gönderinin gömülü kullanıcı adı okunur. Görünen ad kullanıcı adı olarak tahmin edilmez. CR ve açıklama+CR gerçek kullanıcı adı varsa etkinleşir; yoksa neden gösterilir. İndirme motorları değişmedi.

## v0.10 Sade arayüz
- Link, yapıştır ve indir kontrolleri en üstte; format ve kalite ayarları açılır bölümde. Telefon ekranına uygun kompakt düzen ve Enter ile indirme.
- İndir düğmesi tek dosyalı gönderide hazırlama sonrasında mevcut doğrulanmış kaydetme yolunu otomatik başlatır; tekrar indir düğmesi kalır. Çoklu medyada seçim ekranı korunur. Tarayıcı otomatik kaydetmeyi engellerse tekrar indir kullanılabilir.
- İndirme motorları ve dosya aktarım API'si değişmedi. Canlı tarayıcı testi gerekir.

## v0.9.1 Kullanım kolaylığı
- Ayrı indirme izni onay kutusu kaldırıldı. Medyaları hazırla düğmesi ile işlem doğrudan başlar; sayfanın altında kısa kullanım bildirimi vardır. API'nin izin beyanı alanı ve erişim kontrolleri değişmedi. İndirme motorlarına dokunulmadı.

## v0.9 Tarayıcıya dosya aktarımı
- 100 MiB ve altındaki hazırlanan dosyalar aynı kaynaklı fetch ile alınır, HTTP durumu ve boyutu doğrulandıktan sonra yerel Blob bağlantısı ile kaydetme başlatılır. Daha büyük dosyalarda bellek kullanımını sınırlamak için HEAD kontrolü ve doğrudan indirme kullanılır.
- Tekil ve toplu indirme aynı doğrulama yolunu kullanır. ZIP yoktur. Klasöre kaydetme akış tabanlı kalır.
- Hazırlanan dosyalara HEAD desteği, gerçek medya MIME türleri ve kayıp geçici dosya için 404 eklendi. Opaque Origin (null) yalnızca tahmin edilemeyen, süreli dosya bağlantılarının GET/HEAD isteklerinde kabul edilir; diğer kaynak ve host kontrolleri korunur.
- Tarayıcı kaydetmeyi engelleyebilir; arayüz diske kesin kaydedildiğini iddia etmez. Gerçek tarayıcı testi gereklidir. Instagram motorları değiştirilmedi.

## v0.8 Reels düzeltmesi
- /share/reel/ adresleri artık profil adı içeren normal Reel adresleri ile karıştırılmaz; yt-dlp'ye yönlendirilir.
- Reels ön izlemesi ilk olarak yt-dlp kullanır. Başarılı yt-dlp işlemlerindeki uyarılar yanlışlıkla indirme hatası sayılmaz.
- Standart Reel tüm medya modunda yt-dlp başarısız olur ve erişim/istek sınırı hatası yoksa yalnızca herkese açık sayfanın video verisi denenir. Bu yöntem kalite seçimi veya MP3 dönüşümü yapmaz. Açık erişim reddinde işlem durur. Reels indirmesinde fotoğraf başarılı video sayılmaz.
- Instagram /p/ albüm motoru korunur. Albüm ve Reels için ayrı regresyon testleri eklendi. Gerçek platform testleri gereklidir.

## v0.7 Instagram açık gönderi motoru
- Standart Instagram /p/ bağlantılarında tüm medya modu ve ön izleme artık public_ig modülünü kullanır. Yalnızca herkese açık gönderi HTML sayfasının sunduğu gömülü JSON içindeki tam albüm listesi okunur. Özel API, tarayıcı çerezi, giriş bilgisi veya harici indirme servisi kullanılmaz.
- Fotoğraf/video öğeleri albüm sırasıyla ayrı dosyalara alınır; sunulan en yüksek piksel alanlı aday seçilir. Eksik albüm, izinli CDN dışı adres, erişim hatası veya yönlendirme durumunda işlem durur. Kısıtlamalar aşılmaz. Kısa paylaşım linkleri ve Reels önceki motorlarını korur.
- 401/Unauthorized hata sınıflandırması düzeltildi. Canlı Instagram desteği henüz doğrulanmadı; sayfa anonim ziyaretçiye tam albüm verisini sunmazsa bu yöntem de çalışmaz. Yerel prototiptir; sunucuya açmadan önce ağ izolasyonu ve izin kontrolleri gereklidir.

## v0.6 Instagram albüm düzeltmeleri
- Mobil ve kullanıcı adı içeren Instagram gönderi adresleri standart tekil URL'ye dönüştürülür; img_index gibi takip/seçim parametreleri temizlenir.
- Instagram /p/ ve kısa paylaşım bağlantılarında tüm medya modu gallery-dl kullanır; video-only fallback fotoğrafları sessizce atlamasın diye kaldırıldı. Sadece video istiyorsan Video modunu seç.
- Albüm dosya adlarına sıra numarası eklendi; gallery-dl'nin sıra bilgisi korunur. Karışık albümlerde birleşik video akışları istenir.
- Instagram ön izleme ve indirme istekleri aynı anda çalışmaz. Motor hataları erişim/giriş, istek sınırı, kurulum ve bulunamayan içerik olarak sınıflandırılır; ham uzak sunucu hata metni gösterilmez.
- Windows'ta sunucuyu durdurup update-engines.bat ile yt-dlp ve gallery-dl paketlerini güncelleyebilirsin.
- Giriş gerektiren veya engellenmiş gönderiler desteklenmez. Canlı albüm indirme henüz doğrulanmadı; link ve hata mesajı ile teşhis gerekir.

## v0.5 yenilikleri
- YouTube normal video, Shorts, youtu.be, embed ve tamamlanmış yayınların tekil video bağlantıları tanınır. Oynatma listesi ve kanal toplu indirme yok; aktif/canlı ve planlanmış yayınlar indirme filtresiyle reddedilir.
- YouTube kapak görseli, açıklaması ve gerçek @kanal kullanıcı adı mevcutsa kopyalama desteği var.
- 1440p ve 2160p kalite üst sınırları eklendi. Orijinal videonun sunulan akışlarıyla sınırlıdır. Yüksek kalite için FFmpeg gerekir.
- yt-dlp[default] bağımlılığı EJS paketini de kurar. Tam YouTube desteği için ayrıca Deno (güncel sürüm) PATH üzerinde bulunmalıdır. Deno Windows kurulumu: https://docs.deno.com/runtime/getting_started/installation/ . Durum arayüzde gösterilir. YouTube indirme erişimi platforma bağlıdır; canlı platform testleri henüz yapılmadı.
- Çıktı boyutu varsayılan 2048 MiB (2 GiB); motor zaman aşımı 1800 saniye. PowerShell'de sunucuyu başlatmadan önce örneğin `$env:ALLSAVE_MAX_MB="4096"` ve `$env:ALLSAVE_TIMEOUT_SECONDS="3600"` kullanarak değiştirebilirsin. Boyut aralığı 1–16384 MiB, süre 100–7200 saniye. Ayarlar uygulama yeniden başlatıldığında okunur.
- Sınır nihai çıktı toplamına uygulanır; ayrı akışlar ve dönüştürme sırasında daha fazla disk alanı gerekebilir. Bu bir disk kotası değildir. Yalnızca yerel kullanım içindir.
- YouTube'dan yalnızca hizmetin izin verdiği veya gerekli izinlerin alındığı içerikleri indir: https://www.youtube.com/t/terms .

## v0.4 yenilikleri
- Web arayüzünde ZIP yerine ayrı medya dosyaları varsayılan oldu. İndirme izni onaylandıktan sonra Medyaları hazırla ile gerçek dosyalar yerel geçici alana alınır. Fotoğrafların ön izlemesini görüp tek tek seçim yapabilir, tümünü seçebilir, seçilenleri ayrı ayrı indirebilirsin.
- Destekleyen masaüstü tarayıcılarda (Chromium tabanlı) klasöre doğrudan kaydetme seçeneği de var. Mevcut aynı adlı dosyalar için farklı ad aranır. Diğer tarayıcılarda tekil indirme bağlantıları kullanılır. Toplu tarayıcı indirme izni gerekebilir.
- Hazırlanan dosyalar 15 dakika sonra veya seçim ekranı kapatıldığında temizlenir. Aynı anda en fazla 3 hazırlama oturumu tutulur. Yerel diskte beklenmedik kapanış sonrası geçici dosya kalabilir. Sıralama motorun dosya adlarına göre doğal sıralamadır; orijinal gönderi sırası henüz garanti edilmez.
- Yeni API: POST /api/prepare (download ile aynı gövde), GET /api/prepared/{token}/{index}, DELETE /api/prepared/{token}. Eski /api/download geriye uyumluluk için ZIP davranışını korur; yeni web arayüzü bu uç noktayı kullanmaz.
- Medya dosyalarının gerçek platformlardan alınması ve tarayıcı davranışı canlı test gerektirir.

## v0.3 yenilikleri
- Link algılandığında otomatik ön izleme isteği: varsa kapak görseli, çoklu fotoğraf görselleri, paylaşan hesabın kullanıcı adı ve gönderi açıklaması gösterilir.
- Kullanıcı adı, CR metni (ör. cr : @user3131 (tiktok user)), açıklama ve açıklama + CR ayrı ayrı kopyalanabilir.
- Gerçek kullanıcı adı bulunamazsa TikTok/X doğrudan gönderi adresindeki kullanıcı adı ayrı kaynak etiketiyle gösterilir. Görünen ad veya sayısal kimlik kullanıcı adı olarak uydurulmaz. Açıklama bulunamazsa kopyalama düğmesi gösterilmez.
- Ön izleme yt-dlp ve gallery-dl çıktılarından en iyi çabayla alınır; her motor 20 saniye ile sınırlıdır. Ön izleme başarısız olsa da indirme denenebilir. Görseller yalnızca izinli CDN adreslerinden doğrudan tarayıcıda yüklenir; video oynatma henüz yok.
- API: POST /api/preview {"url":"..."}; kullanıcı adı, kaynak, açıklama, via, görseller, metadata_available döner. Canlı platform testleri gereklidir.

## v0.2 yenilikleri
- Tüm medya (otomatik), video ve MP3 modları. Video için en iyi mevcut kalite veya 1080/720/480/360p üst sınırı seçilebilir; çözünürlük yükseltilmez. Uygun akış yoksa işlem hata döndürebilir. Video ve MP3 modları yalnızca yt-dlp motorunu kullanır; çoklu gönderide tüm öğeler garanti edilmez.
- MP3 için FFmpeg ve FFprobe gerekir; uygulama kurulu olup olmadıklarını gösterir. FFmpeg yokken video modunda hazır birleşik ses/video akışı aranır.
- Ek Instagram paylaşım ve Facebook grup gönderisi URL biçimleri tanınır; erişim veya indirme garantisi değildir.
- İndirme hataları ve zaman aşımı mesajları iyileştirildi; Windows ve Linux CI testleri eklendi.

## API
- POST /api/detect JSON: {"url":"https://x.com/user/status/123"}. Platform, URL ve tahmini gönderi türü döner.
- POST /api/download JSON: {"url":"...","authorized":true}. İsteğe bağlı mode (all/video/mp3) ve quality (best/2160/1440/1080/720/480/360; best dışı yalnızca video için). Tek medya veya çoklu medya ZIP yanıtı.
- GET /api/health sürüm ve FFmpeg durumunu döndürür. İzin kutusu bir kullanıcı beyanıdır; hak doğrulaması yapmaz.
- Her indirme motoru varsayılan 1800 saniye çalışır. Çıktıda 30 medya ve varsayılan 2048 MiB sınırı vardır; bu bir çalışma anı disk kotası değildir. Aynı anda bir indirme işi çalışır.

## Durum
- Instagram gönderi/reel, TikTok video/foto/kısa link, Twitter/X status, Facebook video/reel/gönderi/foto/kısa link ve YouTube video/Shorts biçimleri tanınır.
- Link biçimini tanımak medyanın erişilebilir olduğunu göstermez. Post veya short türünün gerçek medya biçimi ancak motor çalıştığında belirlenir.
- Video için yt-dlp; fotoğraf için gallery-dl; karışık gönderilerde uygun motor sırası ve alternatif motor. Gerçek medya desteği henüz test edilmedi.
- Özel, giriş gerektiren, ücretli veya erişimi engellenen içeriklere erişim sağlama özelliği yoktur; hesap bilgisi/cookie istenmez. Hikâye, profil toplu indirme, uygulama mağazası paketleri, arka plan kuyruğu ve kalıcı depolama henüz yok.
- Yerel test sürümü: internete açma. Açık sunucuya geçmeden önce ağ izolasyonu/SSRF önlemleri (yönlendirme ve DNS kontrolleri dahil), işçi süreçlerinin disk/ağ kotaları, erişim yetkilendirmesi, istek limitleri, platform kuralları ve mağaza gereksinimleri değerlendirilmeli.
- Birim testleri sahte motor kullanır.

## Test
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v

Kaynaklar: https://github.com/yt-dlp/yt-dlp ve https://github.com/mikf/gallery-dl

## iOS öncelikli geliştirme
Mobil kapsam: Instagram, TikTok, X / Twitter ve Facebook. YouTube iOS sürümünden çıkarıldı; mevcut yerel web prototipi değişmedi. Gelecekteki mobil API de aynı platform listesini doğrulamalı.
İlk yerel iOS prototipi ve Windows başlatma adımları: [mobile/README.md](mobile/README.md). Web sürümü korunur; sosyal medya indirme yetkileri, gerçek cihaz ve App Store testleri tamamlanmadan yayın yapılmaz.

