import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api';
import { GripVertical, ListOrdered } from 'lucide-react';

// Şubenin ürün sırasını sürükle-bırak ile ayarlar. Yalnızca görünüm sırası değişir; stok/fiyat etkilenmez.
export default function UrunSiralama({ subeId, onNotify }) {
  const [acik, setAcik] = useState(false);
  const [urunler, setUrunler] = useState([]);
  const [ilkSira, setIlkSira] = useState([]);
  const [yukleniyor, setYukleniyor] = useState(false);
  const [islemde, setIslemde] = useState(false);
  const [suruklenenId, setSuruklenenId] = useState(null);
  const listeRef = useRef(null);
  const urunlerRef = useRef([]);
  const suruklemeTemizle = useRef(null);

  const listeyiAyarla = (liste) => {
    urunlerRef.current = liste;
    setUrunler(liste);
  };

  const getir = useCallback(async () => {
    if (!subeId) return;
    setYukleniyor(true);
    try {
      const data = await api.getUrunler({ sube_id: subeId });
      urunlerRef.current = data;
      setUrunler(data);
      setIlkSira(data.map(u => u.id));
    } catch (e) {
      onNotify?.('error', e.message);
    } finally {
      setYukleniyor(false);
    }
  }, [subeId, onNotify]);

  useEffect(() => { if (acik) getir(); }, [acik, getir]);
  useEffect(() => () => suruklemeTemizle.current?.(), []);

  const degisti = urunler.some((u, i) => u.id !== ilkSira[i]);

  const suruklemeBaslat = (e, id) => {
    if (islemde || !listeRef.current) return;
    e.preventDefault();
    const liste = listeRef.current;
    let sonY = e.clientY;
    setSuruklenenId(id);

    // Parmağın/imlecin altındaki satırın yerine taşı.
    const yerlestir = () => {
      const satirlar = [...liste.querySelectorAll('[data-urun-id]')];
      const hedef = satirlar.findIndex(s => {
        const r = s.getBoundingClientRect();
        return sonY >= r.top && sonY < r.bottom;
      });
      const mevcut = urunlerRef.current.findIndex(u => u.id === id);
      if (hedef === -1 || mevcut === -1 || hedef === mevcut) return;
      const yeni = [...urunlerRef.current];
      const [urun] = yeni.splice(mevcut, 1);
      yeni.splice(hedef, 0, urun);
      listeyiAyarla(yeni);
    };

    const hareket = (ev) => { sonY = ev.clientY; yerlestir(); };
    // Liste uzunsa kenara yaklaşınca kendiliğinden kaydır.
    const kaydirici = window.setInterval(() => {
      const r = liste.getBoundingClientRect();
      if (sonY < r.top + 40) liste.scrollTop -= 12;
      else if (sonY > r.bottom - 40) liste.scrollTop += 12;
      else return;
      yerlestir();
    }, 16);

    const bitir = () => {
      window.clearInterval(kaydirici);
      document.removeEventListener('pointermove', hareket);
      document.removeEventListener('pointerup', bitir);
      document.removeEventListener('pointercancel', bitir);
      suruklemeTemizle.current = null;
      setSuruklenenId(null);
    };
    suruklemeTemizle.current = bitir;
    document.addEventListener('pointermove', hareket);
    document.addEventListener('pointerup', bitir);
    document.addEventListener('pointercancel', bitir);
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
    listeyiAyarla([...urunler].sort((a, b) => konum.get(a.id) - konum.get(b.id)));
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
            Sağdaki tutamaçtan tutup ürünü istediğiniz yere sürükleyin, sonra Kaydet'e basın.
          </p>

          {yukleniyor && <div className="empty-state">Yükleniyor...</div>}
          {!yukleniyor && urunler.length === 0 && <div className="empty-state">Bu şubede ürün yok.</div>}

          <div className="product-order-list" ref={listeRef}>
            {!yukleniyor && urunler.map((u, i) => (
              <div className={`product-order-row ${suruklenenId === u.id ? 'dragging' : ''}`} key={u.id} data-urun-id={u.id}>
                <span className="product-order-no">{i + 1}</span>
                <span className="product-order-name">
                  <strong>{u.ad}</strong>
                  <small>{u.urun_id}</small>
                </span>
                <span
                  className="product-order-handle"
                  onPointerDown={e => suruklemeBaslat(e, u.id)}
                  title="Sürükleyerek taşı"
                  aria-label={`${u.ad} ürününü sürükleyerek taşı`}
                >
                  <GripVertical size={20} />
                </span>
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
