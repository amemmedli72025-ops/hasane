-- =====================================================================
--  AquaGuard AI — NÜMUNƏ elanlar (demo / təqdimat üçün)
--  Problemli ərazilər fərz olunub: sensorların göstərdiyi küçələr əsasında.
--  02_announcements.sql-dən SONRA işə salın.
--  Silmək üçün:  delete from public.announcements where title like '[DEMO]%';
-- =====================================================================

insert into public.announcements
  (title, message, level, area_name, lat, lng, radius_m, ends_at)
values
  (
    '[DEMO] Qəza-bərpa işləri: su verilişi dayandırılıb',
    'Azadlıq prospektində magistral boruda sızma aşkarlanıb. Ekipaj yerindədir. Təmir müddətində ətraf binalarda su verilişi müvəqqəti dayandırılıb. Təxmini bərpa vaxtı: 6 saat.',
    'danger', 'Azadlıq prospekti', 40.4180, 49.8700, 800,
    now() + interval '6 hours'
  ),
  (
    '[DEMO] Aşağı su təzyiqi gözlənilir',
    'Neftçilər prospektində şəbəkədə yoxlama aparılır. Növbəti saatlarda yuxarı mərtəbələrdə su təzyiqi aşağı ola bilər. Narahatlığa görə üzr istəyirik.',
    'warning', 'Neftçilər prospekti', 40.3685, 49.8430, 600,
    now() + interval '12 hours'
  ),
  (
    '[DEMO] Güclü yağış: daşqın xəbərdarlığı',
    'Bakıxanov küçəsi ətrafında güclü yağış gözlənilir, drenaj sistemi yüklənə bilər. Zirzəmi və alçaq mərtəbələrdə ehtiyatlı olun, su basmasını "Problem bildir" ilə bizə göndərin.',
    'warning', 'Bakıxanov küçəsi', 40.3950, 49.8200, 700,
    now() + interval '24 hours'
  ),
  (
    '[DEMO] Planlı profilaktik yoxlama',
    'Sabah 10:00–14:00 arası Nizami küçəsində su sayğaclarının və boruların profilaktik yoxlaması aparılacaq. Su verilişi dayandırılmayacaq.',
    'info', 'Nizami küçəsi', 40.3765, 49.8395, 400,
    now() + interval '2 days'
  );
