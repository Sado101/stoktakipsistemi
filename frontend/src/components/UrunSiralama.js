import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { ArrowDown, ArrowUp, ChevronsUp, ListOrdered } from 'lucide-react';

// Şubenin ürün sırasını ayarlar. Yalnızca görünüm sırası değişir; stok/fiyat etkilenmez.
export default function UrunSiralama({ subeId, onNotify }) {
  const [acik, setAcik] = useState(false);
  const [urunler, setUrunler] = useState([]);
  const [ilkSira, setIlkSira] = useState([]);
  const [yukleniyor, setYukleniyor] = useState(false);
  const [islemde, setIslemde] = useState(false);

  const getir = useCallback(async () => {
    if (!subeId) return;
    setYukleniyor(true);
    try {
      const data = await api.getUrunler({ sube_id: subeId });
      setUrunler(data);
      setIlkSira(data.map(u => u.id));
    } catch (e) {
      onNotify?.('error', e.message);
    } finally {
      setYukleniyor(false);
    }
  }, [subeId, onNotify]);

  useEffect(() => { if (acik) getir(); }, [acik, getir]);

  const degisti = urunler.some((u, i) => u.id !== ilkSira[i]);

  const tasi = (index, hedef) => {
    if (hedef < 0 || hedef >= urunler.length || hedef === index) return;
    setUrunler(liste => {
      const yeni = [...liste];
      const [urun] = yeni.splice(index, 1);
      yeni.splice(hedef, 0, urun);
      return yeni;
    });
  };

  const kaydet = async () => {
    setIslemde(true);
    try {
      await api.updateUrunSiralama(subeId, urunler.map(u => u.id));
      setIlkSira(urunler.map(u => u.id));
      onNotify?.('success', 'Ürün sırası kaydedildi.');
    } catch (e) {
      onNotify?.('error', e.message);
    } finally {
      setIslemde(false);
    }
  };

  const vazgec = () => {
    const konum = new Map(ilkSira.map((id, i) => [id, i]));
    setUrunler(liste => [...liste].sort((a, b) => konum.get(a.id) - konum.get(b.id)));
  };

  if (!subeId) return null;

  return (
    <section className="employee-settings card product-order-settings">
      <button className="admin-security-toggle" type="button" onClick={() => setAcik(a => !a)}>
        <span><ListOrdered size={18} /> Ürün Sırası</span>
        <strong>{acik ? 'Kapat' : 'Aç'}</strong>
      </button>

      {acik && (
        <>
          <p className="product-order-hint">
            Ürünlerin Stok, Hareketler, Ürünler ekranlarında ve Excel raporunda hangi sırayla görüneceğini belirleyin.
            Okları kullanıp düzenledikten sonra Kaydet'e basın.
          </p>

          {yukleniyor && <div className="empty-state">Yükleniyor...</div>}
          {!yukleniyor && urunler.length === 0 && <div className="empty-state">Bu şubede ürün yok.</div>}

          <div className="product-order-list">
            {!yukleniyor && urunler.map((u, i) => (
              <div className="product-order-row" key={u.id}>
                <span className="product-order-no">{i + 1}</span>
                <span className="product-order-name">
                  <strong>{u.ad}</strong>
                  <small>{u.urun_id}</small>
                </span>
                <button type="button" className="btn btn-secondary btn-sm" disabled={islemde || i === 0} onClick={() => tasi(i, 0)} title="En üste taşı" aria-label="En üste taşı"><ChevronsUp size={16} /></button>
                <button type="button" className="btn btn-secondary btn-sm" disabled={islemde || i === 0} onClick={() => tasi(i, i - 1)} title="Yukarı taşı" aria-label="Yukarı taşı"><ArrowUp size={16} /></button>
                <button type="button" className="btn btn-secondary btn-sm" disabled={islemde || i === urunler.length - 1} onClick={() => tasi(i, i + 1)} title="Aşağı taşı" aria-label="Aşağı taşı"><ArrowDown size={16} /></button>
              </div>
            ))}
          </div>

          {urunler.length > 0 && (
            <div className="product-order-actions">
              <button type="button" className="btn btn-secondary" disabled={islemde || !degisti} onClick={vazgec}>Vazgeç</button>
              <button type="button" className="btn btn-primary" disabled={islemde || !degisti} onClick={kaydet}>
                {islemde ? 'Kaydediliyor...' : 'Sırayı Kaydet'}
              </button>
            </div>
          )}
        </>
      )}
    </section>
  );
}
