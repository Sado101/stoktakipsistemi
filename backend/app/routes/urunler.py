from flask import Blueprint, request, jsonify
from app import db
from app.models import Urun, Sube, StokHareketi
from app.routes.auth import login_required
from app.routes.permissions import izinli_sube_id, stok_islem_izni
from app.utils.validation import json_body, parse_float, parse_int, require_fields, bad_request
from app.utils.audit import islem_kaydet
from app.utils.fifo import FifoStockError, recalculate_product_fifo

urunler_bp = Blueprint('urunler', __name__)

KATEGORILER = ['ambalaj', 'icecek', 'sos', 'et', 'ekmek', 'tatli', 'kuru_gida', 'manav', 'diger']


def _kategori_dogrula(kategori):
    kategori = kategori or 'diger'
    if kategori not in KATEGORILER:
        return None, bad_request('Kategori geçersiz')
    return kategori, None


@urunler_bp.route('/', methods=['GET'])
@login_required
def get_urunler():
    sube_id, hata = izinli_sube_id(request.args.get('sube_id'))
    if hata:
        return hata
    kategori = request.args.get('kategori')
    if kategori and kategori not in KATEGORILER:
        return bad_request('Kategori geçersiz')
    q = request.args.get('q', '').strip()

    query = Urun.query
    if sube_id:
        query = query.filter_by(sube_id=sube_id)
    if kategori:
        query = query.filter_by(kategori=kategori)
    if q:
        query = query.filter(
            (Urun.ad.ilike(f'%{q}%')) | (Urun.urun_id.ilike(f'%{q}%'))
        )
    urunler = query.order_by(Urun.sube_id.asc(), Urun.sira.asc(), Urun.id.asc()).all()
    return jsonify([u.to_dict() for u in urunler])


@urunler_bp.route('/<int:id>', methods=['GET'])
@login_required
def get_urun(id):
    urun = Urun.query.get_or_404(id)
    _, hata = izinli_sube_id(urun.sube_id)
    if hata:
        return hata
    return jsonify(urun.to_dict())


@urunler_bp.route('/', methods=['POST'])
@login_required
def create_urun():
    data, hata = json_body()
    if hata:
        return hata
    hata = require_fields(data, ['urun_id', 'ad', 'fiyat', 'sube_id'])
    if hata:
        return hata

    urun_id = str(data['urun_id']).strip()
    ad = str(data['ad']).strip()
    if not urun_id or not ad:
        return bad_request('Ürün ID ve ad boş olamaz')

    fiyat, hata = parse_float(data.get('fiyat'), 'fiyat', required=True, min_value=0)
    if hata:
        return hata
    devreden_stok, hata = parse_float(data.get('devreden_stok', 0), 'devreden_stok', min_value=0)
    if hata:
        return hata
    sube_id, hata = parse_int(data.get('sube_id'), 'sube_id', required=True, min_value=1)
    if hata:
        return hata
    kategori, hata = _kategori_dogrula(data.get('kategori', 'diger'))
    if hata:
        return hata

    if not Sube.query.get(sube_id):
        return jsonify({'error': 'Şube bulunamadı'}), 400
    if Urun.query.filter_by(sube_id=sube_id, urun_id=urun_id).first():
        return jsonify({'error': 'Bu ürün ID bu şubede zaten kullanılıyor'}), 400
    engel = stok_islem_izni(sube_id)
    if engel:
        return engel

    # Yeni ürün, şubesinin listesinde en sona eklenir.
    son_sira = db.session.query(db.func.max(Urun.sira)).filter(Urun.sube_id == sube_id).scalar()
    urun = Urun(
        urun_id=urun_id,
        ad=ad,
        fiyat=fiyat,
        kategori=kategori,
        sube_id=sube_id,
        devreden_stok=devreden_stok,
        devreden_birim_fiyat=fiyat,
        sira=(son_sira or 0) + 1
    )
    db.session.add(urun)
    islem_kaydet(sube_id, 'Ürün eklendi', 'Ürün', f'{ad} · Barkod: {urun_id} · Devreden stok: {devreden_stok:g}')
    db.session.commit()
    return jsonify(urun.to_dict()), 201


@urunler_bp.route('/<int:id>', methods=['PUT'])
@login_required
def update_urun(id):
    urun = Urun.query.get_or_404(id)
    data, hata = json_body()
    if hata:
        return hata

    hedef_sube_id = urun.sube_id
    eski_ozet = f'{urun.ad} · Barkod: {urun.urun_id} · Stok: {urun.devreden_stok:g}'
    if 'sube_id' in data:
        hedef_sube_id, hata = parse_int(data.get('sube_id'), 'sube_id', required=True, min_value=1)
        if hata:
            return hata
        if not Sube.query.get(hedef_sube_id):
            return jsonify({'error': 'Şube bulunamadı'}), 400

    engel = stok_islem_izni(urun.sube_id) or stok_islem_izni(hedef_sube_id)
    if engel:
        return engel

    hedef_urun_id = urun.urun_id
    if 'urun_id' in data:
        hedef_urun_id = str(data.get('urun_id', '')).strip()
        if not hedef_urun_id:
            return bad_request('Ürün ID boş olamaz')
    mevcut = Urun.query.filter_by(sube_id=hedef_sube_id, urun_id=hedef_urun_id).first()
    if mevcut and mevcut.id != urun.id:
        return jsonify({'error': 'Bu ürün ID bu şubede zaten kullanılıyor'}), 400
    urun.urun_id = hedef_urun_id
    if 'ad' in data:
        ad = str(data.get('ad', '')).strip()
        if not ad:
            return bad_request('Ürün adı boş olamaz')
        urun.ad = ad
    if 'fiyat' in data:
        fiyat, hata = parse_float(data.get('fiyat'), 'fiyat', required=True, min_value=0)
        if hata:
            return hata
        urun.fiyat = fiyat
        if urun.devreden_birim_fiyat is None:
            urun.devreden_birim_fiyat = fiyat
    if 'kategori' in data:
        kategori, hata = _kategori_dogrula(data.get('kategori'))
        if hata:
            return hata
        urun.kategori = kategori
    if 'sube_id' in data:
        urun.sube_id = hedef_sube_id
    if 'devreden_stok' in data:
        devreden_stok, hata = parse_float(data.get('devreden_stok'), 'devreden_stok', required=True, min_value=0)
        if hata:
            return hata
        urun.devreden_stok = devreden_stok

    yeni_ozet = f'{urun.ad} · Barkod: {urun.urun_id} · Stok: {urun.devreden_stok:g}'
    islem_kaydet(urun.sube_id, 'Ürün güncellendi', 'Ürün', f'{eski_ozet} → {yeni_ozet}')
    try:
        recalculate_product_fifo(urun)
    except FifoStockError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 400
    db.session.commit()
    return jsonify(urun.to_dict())


@urunler_bp.route('/<int:id>', methods=['DELETE'])
@login_required
def delete_urun(id):
    urun = Urun.query.get_or_404(id)
    engel = stok_islem_izni(urun.sube_id)
    if engel:
        return engel
    islem_kaydet(urun.sube_id, 'Ürün silindi', 'Ürün', f'{urun.ad} · Barkod: {urun.urun_id}')
    StokHareketi.query.filter_by(urun_id=id).delete()
    db.session.delete(urun)
    db.session.commit()
    return jsonify({'message': 'Silindi'})


@urunler_bp.route('/siralama', methods=['PUT'])
@login_required
def update_siralama():
    """Bir şubenin ürün sırasını kaydeder. Yalnızca 'sira' alanı değişir."""
    data, hata = json_body()
    if hata:
        return hata
    sube_id, hata = parse_int(data.get('sube_id'), 'sube_id', required=True, min_value=1)
    if hata:
        return hata
    engel = stok_islem_izni(sube_id)
    if engel:
        return engel

    sirali_idler = data.get('urun_idleri')
    if not isinstance(sirali_idler, list) or not all(isinstance(i, int) and not isinstance(i, bool) for i in sirali_idler):
        return bad_request('urun_idleri bir sayı listesi olmalı')

    urunler = {u.id: u for u in Urun.query.filter_by(sube_id=sube_id).all()}
    # Eksik/fazla/tekrarlı liste kabul edilmez; böylece yarım sıra kaydedilemez.
    if len(sirali_idler) != len(urunler) or set(sirali_idler) != set(urunler):
        return bad_request('Liste, şubedeki tüm ürünleri birer kez içermeli. Sayfayı yenileyip tekrar deneyin.')

    for sira, urun_id in enumerate(sirali_idler, start=1):
        urunler[urun_id].sira = sira
    islem_kaydet(sube_id, 'Ürün sırası değişti', 'Ürün', f'{len(sirali_idler)} ürünün sırası güncellendi')
    db.session.commit()
    return jsonify({'message': 'Sıralama kaydedildi'})


@urunler_bp.route('/kategoriler', methods=['GET'])
@login_required
def get_kategoriler():
    return jsonify(KATEGORILER)
