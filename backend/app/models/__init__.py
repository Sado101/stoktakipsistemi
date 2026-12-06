from app import db
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
import json
from werkzeug.security import check_password_hash, generate_password_hash


class AdminAyar(db.Model):
    __tablename__ = 'admin_ayar'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    olusturma = db.Column(db.DateTime, default=datetime.utcnow)
    guncelleme = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'username': self.username,
            'guncelleme': self.guncelleme.strftime('%d.%m.%Y %H:%M') if self.guncelleme else ''
        }

class Sube(db.Model):
    __tablename__ = 'subeler'
    id = db.Column(db.Integer, primary_key=True)
    kod = db.Column(db.String(100), unique=True, nullable=False)
    isim = db.Column(db.String(100), nullable=False)
    sifre = db.Column(db.String(100), nullable=False, default='123456')
    adres = db.Column(db.String(250), nullable=True)
    telefon = db.Column(db.String(30), nullable=True)
    olusturma = db.Column(db.DateTime, nullable=True, default=datetime.utcnow)
    aktif = db.Column(db.Boolean, nullable=False, default=True)
    bloke_bitis = db.Column(db.DateTime, nullable=True)
    stok_islem_izin = db.Column(db.Boolean, nullable=False, default=True)
    rapor_izin = db.Column(db.Boolean, nullable=False, default=True)
    urunler = db.relationship('Urun', backref='sube', lazy=True)
    calisanlar = db.relationship('Calisan', backref='sube', lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        bloke_aktif = bool(self.bloke_bitis and self.bloke_bitis > datetime.utcnow())
        return {
            'id': self.id, 'kod': self.kod, 'isim': self.isim,
            'adres': self.adres or '', 'telefon': self.telefon or '',
            'olusturma': self.olusturma.strftime('%d.%m.%Y') if self.olusturma else '',
            'aktif': bool(self.aktif),
            'bloke_bitis': self.bloke_bitis.strftime('%Y-%m-%d') if self.bloke_bitis else '',
            'bloke_bitis_gorunum': self.bloke_bitis.strftime('%d.%m.%Y') if self.bloke_bitis else '',
            'bloke_aktif': bloke_aktif,
            'stok_islem_izin': bool(self.stok_islem_izin),
            'rapor_izin': bool(self.rapor_izin),
        }


class Calisan(db.Model):
    __tablename__ = 'calisanlar'
    id = db.Column(db.Integer, primary_key=True)
    sube_id = db.Column(db.Integer, db.ForeignKey('subeler.id'), nullable=False, index=True)
    ad = db.Column(db.String(100), nullable=False)
    pin_hash = db.Column(db.String(255), nullable=False)
    aktif = db.Column(db.Boolean, nullable=False, default=True)
    olusturma = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('sube_id', 'ad', name='uq_calisan_sube_ad'),)

    def set_pin(self, pin):
        self.pin_hash = generate_password_hash(str(pin))

    def pin_dogru(self, pin):
        return check_password_hash(self.pin_hash, str(pin))

    def to_dict(self):
        return {
            'id': self.id, 'sube_id': self.sube_id, 'ad': self.ad,
            'aktif': bool(self.aktif),
            'olusturma': self.olusturma.strftime('%d.%m.%Y') if self.olusturma else '',
        }

class Urun(db.Model):
    __tablename__ = 'urunler'
    id = db.Column(db.Integer, primary_key=True)
    urun_id = db.Column(db.String(50), nullable=False)
    ad = db.Column(db.String(150), nullable=False)
    fiyat = db.Column(db.Float, nullable=False, default=0.0)
    kategori = db.Column(db.String(50), nullable=False, default='diger')
    sube_id = db.Column(db.Integer, db.ForeignKey('subeler.id'), nullable=False)
    devreden_stok = db.Column(db.Float, nullable=False, default=0.0)
    devreden_birim_fiyat = db.Column(db.Float, nullable=True)
    sira = db.Column(db.Integer, nullable=True)
    hareketler = db.relationship('StokHareketi', backref='urun', lazy=True)

    __table_args__ = (db.UniqueConstraint('sube_id', 'urun_id', name='uq_urun_sube_urun_id'),)

    def donem_stoklari(self, ay, yil):
        """Dönem devredeni, o aydan önceki bütün hareketlerin sonucudur."""
        ay, yil = int(ay), int(yil)
        baslangic = date(yil, ay, 1)
        bitis = date(yil + 1, 1, 1) if ay == 12 else date(yil, ay + 1, 1)

        def toplam(hareket_turu, once=False):
            query = db.session.query(db.func.coalesce(db.func.sum(StokHareketi.miktar), 0)).filter(
                StokHareketi.urun_id == self.id,
                StokHareketi.hareket_turu == hareket_turu,
            )
            if once:
                query = query.filter(StokHareketi.tarih < baslangic)
            else:
                query = query.filter(StokHareketi.tarih >= baslangic, StokHareketi.tarih < bitis)
            return float(query.scalar() or 0)

        onceki_giris = toplam('giris', once=True)
        onceki_cikis = toplam('cikis', once=True)
        devreden = float(self.devreden_stok or 0) + onceki_giris - onceki_cikis
        giris = toplam('giris')
        cikis = toplam('cikis')
        return devreden, giris, cikis, devreden + giris - cikis

    def hareket_degeri(self, hareket_turu, ay=None, yil=None):
        query = db.session.query(
            db.func.coalesce(
                db.func.sum(StokHareketi.miktar * db.func.coalesce(StokHareketi.birim_fiyat, self.fiyat)),
                0
            )
        ).filter(
            StokHareketi.urun_id == self.id,
            StokHareketi.hareket_turu == hareket_turu,
        )
        if ay and yil:
            ay, yil = int(ay), int(yil)
            baslangic = date(yil, ay, 1)
            bitis = date(yil + 1, 1, 1) if ay == 12 else date(yil, ay + 1, 1)
            query = query.filter(StokHareketi.tarih >= baslangic, StokHareketi.tarih < bitis)
        return round(float(query.scalar() or 0), 2)

    def _unit_price(self, value=None, fallback=None):
        fallback_value = float(fallback or 0) if fallback is not None else None
        if value is not None:
            parsed = float(value or 0)
            if parsed <= 0 and fallback_value and fallback_value > 0:
                return fallback_value
            return parsed
        if fallback_value is not None:
            return fallback_value
        return float(self.fiyat or 0)

    def _historical_unit_price(self, cutoff_date=None):
        """Kapalı dönemlerde, o döneme kadar bilinen son giriş fiyatını kullanır."""
        query = StokHareketi.query.filter(
            StokHareketi.urun_id == self.id,
            StokHareketi.hareket_turu == 'giris',
            StokHareketi.birim_fiyat.isnot(None),
            StokHareketi.birim_fiyat > 0.01,
        )
        if cutoff_date is not None:
            query = query.filter(StokHareketi.tarih < cutoff_date)
        son_giris = query.order_by(StokHareketi.tarih.desc(), StokHareketi.id.desc()).first()
        if son_giris:
            return float(son_giris.birim_fiyat or 0)

        ilk_giris = StokHareketi.query.filter(
            StokHareketi.urun_id == self.id,
            StokHareketi.hareket_turu == 'giris',
            StokHareketi.birim_fiyat.isnot(None),
            StokHareketi.birim_fiyat > 0.01,
        ).order_by(StokHareketi.tarih.asc(), StokHareketi.id.asc()).first()
        if ilk_giris:
            return float(ilk_giris.birim_fiyat or 0)

        return self._unit_price(self.devreden_birim_fiyat, self.fiyat)

    def fifo_stok_degeri(self, before_date=None, fallback_price=None):
        """FIFO'ya göre belirtilen tarihten önce elde kalan stok değerini hesaplar."""
        layers = []
        oversold_debt = 0.0
        devreden_miktar = float(self.devreden_stok or 0)
        first_entry = StokHareketi.query.filter(
            StokHareketi.urun_id == self.id,
            StokHareketi.hareket_turu == 'giris',
            StokHareketi.birim_fiyat > 0.01,
        ).order_by(StokHareketi.tarih.asc(), StokHareketi.id.asc()).first()
        first_entry_price = float(first_entry.birim_fiyat) if first_entry else 0
        devreden_fiyat = self._unit_price(self.devreden_birim_fiyat, fallback_price if fallback_price is not None else self.fiyat)
        if devreden_fiyat <= 0.01 and first_entry_price > 0:
            devreden_fiyat = first_entry_price
        if devreden_miktar > 0:
            layers.append({'miktar': devreden_miktar, 'fiyat': devreden_fiyat})

        query = StokHareketi.query.filter(StokHareketi.urun_id == self.id)
        if before_date is not None:
            query = query.filter(StokHareketi.tarih < before_date)
        hareketler = query.order_by(StokHareketi.tarih.asc(), StokHareketi.id.asc()).all()

        for hareket in hareketler:
            miktar = float(hareket.miktar or 0)
            if miktar <= 0:
                continue
            if hareket.hareket_turu == 'giris':
                debt_payment = min(oversold_debt, miktar)
                oversold_debt -= debt_payment
                kalan_giris = miktar - debt_payment
                if kalan_giris > 0.0000001:
                    fiyat = self._unit_price(
                        hareket.birim_fiyat,
                        first_entry_price or (fallback_price if fallback_price is not None else self.fiyat),
                    )
                    if fiyat <= 0.01 and first_entry_price > 0:
                        fiyat = first_entry_price
                    layers.append({'miktar': kalan_giris, 'fiyat': fiyat})
            elif hareket.hareket_turu == 'cikis':
                kalan = miktar
                for layer in layers:
                    if kalan <= 0:
                        break
                    alinacak = min(float(layer['miktar'] or 0), kalan)
                    layer['miktar'] = float(layer['miktar'] or 0) - alinacak
                    kalan -= alinacak
                layers = [l for l in layers if float(l['miktar'] or 0) > 0.0000001]
                if kalan > 0.0000001:
                    oversold_debt += kalan

        return round(sum(float(l['miktar'] or 0) * float(l['fiyat'] or 0) for l in layers), 2)

    def to_dict(self, ay=None, yil=None):
        from sqlalchemy import func, extract
        from datetime import date
        query_giris = db.session.query(func.coalesce(func.sum(StokHareketi.miktar), 0)).filter(
            StokHareketi.urun_id == self.id,
            StokHareketi.hareket_turu == 'giris'
        )
        query_cikis = db.session.query(func.coalesce(func.sum(StokHareketi.miktar), 0)).filter(
            StokHareketi.urun_id == self.id,
            StokHareketi.hareket_turu == 'cikis'
        )
        devreden_deger = None
        toplam_deger = None
        if ay and yil:
            devreden, gelen, giden, guncel = self.donem_stoklari(ay, yil)
            ay_int, yil_int = int(ay), int(yil)
            baslangic = date(yil_int, ay_int, 1)
            bitis = date(yil_int + 1, 1, 1) if ay_int == 12 else date(yil_int, ay_int + 1, 1)
            bugun = datetime.now(ZoneInfo('Europe/Istanbul')).date()
            kapali_donem = bitis <= bugun
            if kapali_donem:
                donem_fiyati = self._historical_unit_price(cutoff_date=bitis)
                devreden_deger = self.fifo_stok_degeri(before_date=baslangic, fallback_price=donem_fiyati)
                toplam_deger = self.fifo_stok_degeri(before_date=bitis, fallback_price=donem_fiyati)
            else:
                donem_fiyati = self._unit_price(self.fiyat, self.devreden_birim_fiyat)
                devreden_deger = round(max(float(devreden or 0), 0) * donem_fiyati, 2)
                toplam_deger = round(max(float(guncel or 0), 0) * donem_fiyati, 2)
        else:
            gelen = float(query_giris.scalar() or 0)
            giden = float(query_cikis.scalar() or 0)
            devreden = float(self.devreden_stok or 0)
            guncel = devreden + gelen - giden
            donem_fiyati = self._unit_price(self.fiyat, self.devreden_birim_fiyat)
            devreden_deger = round(max(devreden, 0) * donem_fiyati, 2)
            toplam_deger = round(max(guncel, 0) * donem_fiyati, 2)
        return {
            'id': self.id,
            'urun_id': self.urun_id,
            'ad': self.ad,
            'fiyat': donem_fiyati,
            'devreden_birim_fiyat': self._unit_price(self.devreden_birim_fiyat, donem_fiyati),
            'kategori': self.kategori,
            'sube_id': self.sube_id,
            'sube_isim': self.sube.isim if self.sube else '',
            'devreden_stok': float(devreden),
            'gelen': float(gelen),
            'giden': float(giden),
            'guncel_stok': float(guncel),
            'devreden_deger': devreden_deger,
            'gelen_deger': self.hareket_degeri('giris', ay=ay, yil=yil),
            'kullanilan_deger': self.hareket_degeri('cikis', ay=ay, yil=yil),
            'toplam_deger': toplam_deger
        }

class StokHareketi(db.Model):
    __tablename__ = 'stok_hareketleri'
    id = db.Column(db.Integer, primary_key=True)
    urun_id = db.Column(db.Integer, db.ForeignKey('urunler.id'), nullable=False)
    hareket_turu = db.Column(db.String(10), nullable=False)
    miktar = db.Column(db.Float, nullable=False)
    birim_fiyat = db.Column(db.Float, nullable=True)
    fifo_detay = db.Column(db.Text, nullable=True)
    tarih = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    aciklama = db.Column(db.String(250))
    islemi_yapan = db.Column(db.String(100), nullable=True)
    islem_kaynagi = db.Column(db.String(30), nullable=True)
    olusturma = db.Column(db.DateTime, nullable=True, default=datetime.utcnow)

    def to_dict(self):
        olusturma = self.olusturma
        if olusturma and olusturma.tzinfo is None:
            olusturma = olusturma.replace(tzinfo=timezone.utc)
        yerel_olusturma = olusturma.astimezone(ZoneInfo('Europe/Istanbul')) if olusturma else None
        fifo_detay = []
        if self.fifo_detay:
            try:
                fifo_detay = json.loads(self.fifo_detay)
            except Exception:
                fifo_detay = []
        return {
            'id': self.id,
            'urun_id': self.urun_id,
            'urun_ad': self.urun.ad if self.urun else '',
            'hareket_turu': self.hareket_turu,
            'miktar': self.miktar,
            'birim_fiyat': float(self.birim_fiyat if self.birim_fiyat is not None else (self.urun.fiyat if self.urun else 0)),
            'hareket_degeri': round(float(self.miktar or 0) * float(self.birim_fiyat if self.birim_fiyat is not None else (self.urun.fiyat if self.urun else 0)), 2),
            'fifo_detay': fifo_detay,
            'tarih': self.tarih.strftime('%d.%m.%Y'),
            'tarih_iso': self.tarih.strftime('%Y-%m-%d'),
            'saat': yerel_olusturma.strftime('%H:%M') if yerel_olusturma else '',
            'olusturma': yerel_olusturma.strftime('%d.%m.%Y %H:%M') if yerel_olusturma else '',
            'aciklama': self.aciklama,
            'islemi_yapan': self.islemi_yapan or 'Eski kayıt',
            'islem_kaynagi': self.islem_kaynagi or '',
        }


class IslemKaydi(db.Model):
    __tablename__ = 'islem_kayitlari'
    id = db.Column(db.Integer, primary_key=True)
    sube_id = db.Column(db.Integer, db.ForeignKey('subeler.id'), nullable=True, index=True)
    islemi_yapan = db.Column(db.String(100), nullable=False)
    islem = db.Column(db.String(50), nullable=False)
    varlik = db.Column(db.String(50), nullable=False)
    detay = db.Column(db.String(500), nullable=True)
    olusturma = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)

    def to_dict(self):
        zaman = self.olusturma
        if zaman and zaman.tzinfo is None:
            zaman = zaman.replace(tzinfo=timezone.utc)
        yerel = zaman.astimezone(ZoneInfo('Europe/Istanbul')) if zaman else None
        sube = db.session.get(Sube, self.sube_id) if self.sube_id else None
        return {
            'id': self.id, 'sube_id': self.sube_id,
            'sube_isim': sube.isim if sube else 'Genel',
            'islemi_yapan': self.islemi_yapan, 'islem': self.islem,
            'varlik': self.varlik, 'detay': self.detay or '',
            'tarih': yerel.strftime('%d.%m.%Y') if yerel else '',
            'saat': yerel.strftime('%H:%M') if yerel else '',
        }

class AylikArsiv(db.Model):
    __tablename__ = 'aylik_arsiv'
    id = db.Column(db.Integer, primary_key=True)
    ay = db.Column(db.Integer, nullable=False)
    yil = db.Column(db.Integer, nullable=False)
    sube_id = db.Column(db.Integer, db.ForeignKey('subeler.id'), nullable=True)
    ad = db.Column(db.String(100))
    veri = db.Column(db.Text)
    olusturma = db.Column(db.DateTime, default=datetime.utcnow)
    guncelleme = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'ay': self.ay,
            'yil': self.yil,
            'sube_id': self.sube_id,
            'ad': self.ad,
            'veri': json.loads(self.veri) if self.veri else {},
            'olusturma': self.olusturma.strftime('%d.%m.%Y %H:%M') if self.olusturma else ''
        }
