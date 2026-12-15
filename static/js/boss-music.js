/*
 * Música da luta na página de cada boss (o disco que toca na arena).
 * Começa sozinha com som. Se o navegador bloquear o som antes de a pessoa mexer na página,
 * ela começa no primeiro clique ou tecla. Quem tirar o som continua sem som nos outros bosses.
 *
 * HTML: <div id="bossMusic" data-music="/static/wiki/music/creator.ogg"> com os botões #bossMusicPlay e #bossMusicMute.
 */
(function () {
  const player = document.getElementById('bossMusic');
  if (!player) return;
  const playButton = document.getElementById('bossMusicPlay');
  const muteButton = document.getElementById('bossMusicMute');
  const MUTED_PREFERENCE = 'reliquia-boss-music-muted';

  const music = new Audio(player.dataset.music);
  music.loop = true;
  music.volume = 0.5;
  music.muted = localStorage.getItem(MUTED_PREFERENCE) === '1';

  function showState() {
    const isPlaying = !music.paused;
    playButton.innerHTML = isPlaying ? '<i class="bi bi-pause-fill"></i>' : '<i class="bi bi-play-fill"></i>';
    playButton.title = isPlaying ? 'Pausar' : 'Tocar';
    muteButton.innerHTML = music.muted ? '<i class="bi bi-volume-mute-fill"></i>' : '<i class="bi bi-volume-up-fill"></i>';
    muteButton.title = music.muted ? 'Ligar o som' : 'Tirar o som';
    player.classList.toggle('is-playing', isPlaying);
  }

  function startWhenThePersonInteracts() {
    const startOnce = (event) => {
      if (player.contains(event.target)) return; // o botão do player cuida do próprio clique
      document.removeEventListener('pointerdown', startOnce, true);
      document.removeEventListener('keydown', startOnce, true);
      if (music.paused && !player.dataset.pausedByPerson) music.play().then(showState).catch(showState);
    };
    document.addEventListener('pointerdown', startOnce, true);
    document.addEventListener('keydown', startOnce, true);
  }

  playButton.addEventListener('click', () => {
    if (music.paused) {
      delete player.dataset.pausedByPerson;
      music.play().then(showState).catch(showState);
    } else {
      player.dataset.pausedByPerson = '1';
      music.pause();
      showState();
    }
  });

  muteButton.addEventListener('click', () => {
    music.muted = !music.muted;
    localStorage.setItem(MUTED_PREFERENCE, music.muted ? '1' : '0');
    showState();
  });

  showState();
  music.play().then(showState).catch(() => {
    showState();
    startWhenThePersonInteracts();
  });
})();
