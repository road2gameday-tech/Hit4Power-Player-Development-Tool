// Theme toggle
(function(){
  const key = 'h4p-theme';
  const saved = localStorage.getItem(key);
  if (saved) document.documentElement.setAttribute('data-theme', saved);
  document.getElementById('themeToggle')?.addEventListener('click', () => {
    const cur = document.documentElement.getAttribute('data-theme') || 'dark';
    const next = cur === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem(key, next);
  });
})();

// Star toggle
document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.star');
  if (!btn) return;
  const playerId = btn.dataset.player;
  try {
    const res = await fetch('/toggle_star', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({ player_id: Number(playerId) })
    });
    const data = await res.json();
    if (data.ok) {
      btn.classList.toggle('on', data.starred);
      // update badges if present
      const badges = document.querySelectorAll('.badge');
      if (badges.length && typeof data.my_count === 'number') {
        badges.forEach(b=> b.textContent = data.my_count);
      }
    } else {
      alert(data.message || 'Failed to update');
    }
  } catch (err) {
    console.error(err);
    alert('Network error.');
  }
});
