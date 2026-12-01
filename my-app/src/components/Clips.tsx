import { useEffect, useRef, useState, type TouchEvent } from 'react';
import { createPortal } from 'react-dom';

const SUPABASE_STORAGE_URL = "https://eimlzbkakcjlletqxoks.supabase.co/storage/v1/object/public/clips";
const SEUIL_SWIPE = 60;

interface Clip {
  id: string;
  date_creation: string;
  nom_fichier: string;
  chemin_fichier: string;
}

const urlClip = (clip: Clip) => `${SUPABASE_STORAGE_URL}/${clip.chemin_fichier}`;

const formaterDuree = (secondes: number) =>
  `${Math.floor(secondes / 60)}:${String(Math.floor(secondes % 60)).padStart(2, '0')}`;

const formaterDate = (iso: string) => {
  const date = new Date(iso);
  const aujourdhui = new Date();
  const hier = new Date();
  hier.setDate(aujourdhui.getDate() - 1);
  const heure = date.toLocaleTimeString('fr-BE', { hour: '2-digit', minute: '2-digit' });

  if (date.toDateString() === aujourdhui.toDateString()) return `Aujourd'hui · ${heure}`;
  if (date.toDateString() === hier.toDateString()) return `Hier · ${heure}`;
  return `${date.toLocaleDateString('fr-BE', { day: '2-digit', month: 'short' })} · ${heure}`;
};

interface MiniatureProps {
  clip: Clip;
  numero: number;
  onOuvrir: () => void;
}

const Miniature = ({ clip, numero, onOuvrir }: MiniatureProps) => {
  const [duree, setDuree] = useState<number | null>(null);
  const [erreur, setErreur] = useState(false);

  return (
    <button type="button" className="clip-thumb" onClick={onOuvrir} aria-label={`Lire le clip du ${formaterDate(clip.date_creation)}`}>
      <div className="clip-frame bracket">
        {erreur ? (
          <span className="clip-error">Signal perdu</span>
        ) : (
          <video
            src={`${urlClip(clip)}#t=0.5`}
            preload="metadata"
            muted
            playsInline
            tabIndex={-1}
            onLoadedMetadata={(e) => setDuree(e.currentTarget.duration)}
            onError={() => setErreur(true)}
          />
        )}
        <span className="clip-play" />
        {duree !== null && Number.isFinite(duree) && (
          <span className="clip-duration">{formaterDuree(duree)}</span>
        )}
      </div>
      <div className="clip-info">
        <span className="label">Clip {String(numero).padStart(2, '0')}</span>
        <span className="clip-date">{formaterDate(clip.date_creation)}</span>
        <span className="clip-cta">Lire ›</span>
      </div>
    </button>
  );
};

interface LecteurProps {
  clips: Clip[];
  index: number;
  onChanger: (index: number) => void;
  onFermer: () => void;
}

const Lecteur = ({ clips, index, onChanger, onFermer }: LecteurProps) => {
  const clip = clips[index];
  const debutSwipe = useRef<number | null>(null);
  const aPrecedent = index > 0;
  const aSuivant = index < clips.length - 1;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onFermer();
      if (e.key === 'ArrowLeft' && aPrecedent) onChanger(index - 1);
      if (e.key === 'ArrowRight' && aSuivant) onChanger(index + 1);
    };
    const overflowAvant = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = overflowAvant;
      window.removeEventListener('keydown', onKey);
    };
  }, [index, aPrecedent, aSuivant, onChanger, onFermer]);

  const onTouchStart = (e: TouchEvent) => {
    debutSwipe.current = (e.target as Element).tagName === 'VIDEO' ? null : e.touches[0].clientX;
  };

  const onTouchEnd = (e: TouchEvent) => {
    if (debutSwipe.current === null) return;
    const ecart = e.changedTouches[0].clientX - debutSwipe.current;
    debutSwipe.current = null;
    if (ecart < -SEUIL_SWIPE && aSuivant) onChanger(index + 1);
    if (ecart > SEUIL_SWIPE && aPrecedent) onChanger(index - 1);
  };

  return (
    <div
      className="player"
      role="dialog"
      aria-modal="true"
      aria-label="Lecteur de clips"
      onClick={(e) => e.target === e.currentTarget && onFermer()}
      onTouchStart={onTouchStart}
      onTouchEnd={onTouchEnd}
    >
      <div className="player-bar">
        <span className="screen-tag">// Cam 01 · Clip {index + 1}/{clips.length}</span>
        <button type="button" className="player-close" onClick={onFermer} aria-label="Fermer">
          ✕
        </button>
      </div>

      <div className="player-frame bracket">
        <video key={clip.id} src={urlClip(clip)} controls autoPlay playsInline />
      </div>

      <span className="label player-date">{formaterDate(clip.date_creation)}</span>

      <div className="player-nav">
        <button type="button" className="btn" disabled={!aPrecedent} onClick={() => onChanger(index - 1)}>
          ‹ Plus récent
        </button>
        <button type="button" className="btn" disabled={!aSuivant} onClick={() => onChanger(index + 1)}>
          Plus ancien ›
        </button>
      </div>
    </div>
  );
};

const Clips = ({ clips }: { clips: Clip[] }) => {
  const [ouvert, setOuvert] = useState<number | null>(null);

  return (
    <div className="dashboard-card bracket full-width clips">
      <div className="clips-header">
        <span className="label">Clips · Cam 01</span>
        <span className="label">{clips.length}/10</span>
      </div>

      {clips.length === 0 ? (
        <span className="empty-state">Aucun clip disponible</span>
      ) : (
        <div className="clips-list">
          {clips.map((clip, i) => (
            <Miniature key={clip.id} clip={clip} numero={i + 1} onOuvrir={() => setOuvert(i)} />
          ))}
        </div>
      )}

      {ouvert !== null && clips[ouvert] &&
        createPortal(
          <Lecteur clips={clips} index={ouvert} onChanger={setOuvert} onFermer={() => setOuvert(null)} />,
          document.body,
        )}
    </div>
  );
};

export default Clips;
