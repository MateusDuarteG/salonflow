const steps = [...document.querySelectorAll('.booking-step')];
const indicators = [...document.querySelectorAll('.booking-progress .step')];
const urlParams = new URLSearchParams(window.location.search);

const unitSlug = (urlParams.get('unit') || urlParams.get('unit_slug') || '').trim();
let catalog = null;

function prefillClientFromUrl() {
  const nameParam = (urlParams.get('client_name') || urlParams.get('name') || '').trim();
  const phoneParam = (urlParams.get('client_phone') || urlParams.get('phone') || '').trim();
  const nameInput = document.getElementById('clientName');
  const phoneInput = document.getElementById('clientPhone');

  if (nameInput && nameParam) nameInput.value = nameParam;
  if (phoneInput && phoneParam) phoneInput.value = phoneParam;
}

function renderCatalogOptions(data) {
  const step1 = document.querySelector('[data-step="1"]');
  const nextBtn1 = step1?.querySelector('[data-next]');
  if (step1 && nextBtn1 && Array.isArray(data.services) && data.services.length > 0) {
    step1.querySelectorAll('label.service-choice').forEach(el => el.remove());
    data.services.forEach((s, idx) => {
      const priceText = s.price != null ? `R$ ${Number(s.price).toFixed(0)}` : '';
      const durationMin = Number(s.duration_minutes) || 45;
      const durationText = s.duration_minutes ? ` · ${s.duration_minutes} min` : '';
      const label = document.createElement('label');
      label.className = 'service-choice';
      label.innerHTML = `
        <input type="radio" name="service" value="${escapeHtml(s.name)}" data-service-id="${s.id}" data-duration-minutes="${durationMin}" ${idx === 0 ? 'checked' : ''}>
        <span><b>${escapeHtml(s.name)}</b><small>${escapeHtml(s.description || 'Serviço disponível')}${durationText}</small></span>
        <strong>${escapeHtml(priceText)}</strong>
      `;
      step1.insertBefore(label, nextBtn1);
    });
  }

  const step2 = document.querySelector('[data-step="2"]');
  const btnRow2 = step2?.querySelector('.button-row');
  if (step2 && btnRow2 && Array.isArray(data.professionals)) {
    step2.querySelectorAll('label.professional-choice').forEach(el => el.remove());

    const anyLabel = document.createElement('label');
    anyLabel.className = 'professional-choice';
    anyLabel.innerHTML = `
      <input type="radio" name="professional" value="Sem preferência" checked>
      <span class="avatar team-a">✳</span>
      <span><b>Sem preferência</b><small>Primeiro horário disponível</small></span>
    `;
    step2.insertBefore(anyLabel, btnRow2);

    data.professionals.forEach((p, idx) => {
      const init = String(p.name || 'P').split(' ').slice(0, 2).map(x => x[0]).join('').toUpperCase();
      const label = document.createElement('label');
      label.className = 'professional-choice';
      label.innerHTML = `
        <input type="radio" name="professional" value="${escapeHtml(p.name)}" data-professional-id="${p.id}">
        <span class="avatar ${idx % 2 === 0 ? 'team-a' : 'team-c'}">${escapeHtml(init)}</span>
        <span><b>${escapeHtml(p.name)}</b><small>${escapeHtml(p.specialty || 'Profissional')}</small></span>
      `;
      step2.insertBefore(label, btnRow2);
    });
  }

  const eyebrow = document.querySelector('.booking-intro .eyebrow');
  if (eyebrow && (data.unit_name || data.company_name)) {
    const comp = (data.company_name || '').toUpperCase();
    const unit = (data.unit_name || '').toUpperCase();
    eyebrow.textContent = comp && unit ? `${comp} · ${unit}` : (unit || comp);
  }
}

function timeToMinutes(hhmm) {
  const [h, m] = String(hhmm || '00:00').split(':').map(Number);
  return (h || 0) * 60 + (m || 0);
}

function minutesToTime(totalMin) {
  const h = String(Math.floor(totalMin / 60)).padStart(2, '0');
  const m = String(totalMin % 60).padStart(2, '0');
  return `${h}:${m}`;
}

function getSelectedServiceDuration() {
  const checked = document.querySelector('input[name="service"]:checked');
  const dur = Number(checked?.dataset?.durationMinutes || 45);
  return dur > 0 ? dur : 45;
}

function getSelectedProfessionalId() {
  const checked = document.querySelector('input[name="professional"]:checked');
  const id = checked?.dataset?.professionalId;
  return id ? Number(id) : null;
}

async function fetchBusySlotsForDate(dateStr, proId) {
  if (!dateStr) return [];
  const activeUnitSlug = catalog?.unit_slug || catalog?.unit?.slug || unitSlug || '';
  const params = new URLSearchParams({ date: dateStr });
  if (activeUnitSlug) params.set('unit', activeUnitSlug);
  if (proId) params.set('professional_id', String(proId));

  try {
    const res = await fetch(`/api/public/busy-slots?${params.toString()}`);
    if (!res.ok) return [];
    const data = await res.json();
    return Array.isArray(data.busy_slots) ? data.busy_slots : [];
  } catch (_) {
    return [];
  }
}

async function renderAvailableTimeSlots() {
  const timeGrid = document.querySelector('.time-grid');
  const dateEl = document.getElementById('clientDate');
  if (!timeGrid || !dateEl) return;

  const selectedDate = dateEl.value;
  if (!selectedDate) return;

  const openMin = timeToMinutes(catalog?.open_hour || '09:00');
  const closeMin = timeToMinutes(catalog?.close_hour || '22:00');
  const durationMin = getSelectedServiceDuration();
  const proId = getSelectedProfessionalId();
  const stepMin = 45;

  const now = new Date();
  const todayLocalStr = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const isToday = selectedDate === todayLocalStr;
  const nowMinutes = now.getHours() * 60 + now.getMinutes();

  const busySlots = await fetchBusySlotsForDate(selectedDate, proId);

  const availableTimes = [];
  for (let startMin = openMin; startMin + durationMin <= closeMin; startMin += stepMin) {
    if (isToday && startMin <= nowMinutes) {
      continue;
    }

    const endMin = startMin + durationMin;
    const overlapsBusy = busySlots.some(b => {
      const bStart = Number(b.start_minutes);
      const bEnd = Number(b.end_minutes);
      return startMin < bEnd && endMin > bStart;
    });

    if (!overlapsBusy) {
      availableTimes.push(minutesToTime(startMin));
    }
  }

  if (availableTimes.length === 0) {
    timeGrid.innerHTML = '<p class="subheading" style="grid-column:1/-1;margin:8px 0;">Sem horários disponíveis para esta data/serviço. Tente outra data ou profissional.</p>';
    return;
  }

  timeGrid.innerHTML = availableTimes.map((t, idx) => `
    <label>
      <input type="radio" name="time" value="${escapeHtml(t)}" ${idx === 0 ? 'checked' : ''}>
      <span>${escapeHtml(t)}</span>
    </label>
  `).join('');
}

async function loadCatalog() {
  try {
    const query = unitSlug ? `?unit=${encodeURIComponent(unitSlug)}` : '';
    const response = await fetch(`/api/public/catalog${query}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Não foi possível carregar a unidade.');
    catalog = data;
    renderCatalogOptions(data);
    await renderAvailableTimeSlots();
  } catch (e) {
    console.error(e);
  }
}

function goStep(n) {
  steps.forEach(s => s.classList.toggle('hidden', Number(s.dataset.step) !== n));
  indicators.forEach((s, i) => s.classList.toggle('active', i < n));
  if (n === 3) {
    renderAvailableTimeSlots();
  }
}

document.querySelectorAll('[data-next]').forEach(b => b.addEventListener('click', () => goStep(Number(b.dataset.next))));
document.querySelectorAll('[data-back]').forEach(b => b.addEventListener('click', () => goStep(Number(b.dataset.back))));

const dateInput = document.getElementById('clientDate');
if (dateInput) {
  const now = new Date();
  const todayIso = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  dateInput.min = todayIso;
  dateInput.value = todayIso;
  dateInput.addEventListener('change', renderAvailableTimeSlots);
}

document.addEventListener('change', e => {
  if (e.target.matches('input[name="service"], input[name="professional"]')) {
    renderAvailableTimeSlots();
  }
});

document.getElementById('confirmBooking').addEventListener('click', async () => {
  const name = document.getElementById('clientName').value.trim();
  const phone = document.getElementById('clientPhone').value.trim();
  const email = (document.getElementById('clientEmail')?.value || '').trim();
  if (!name || !phone) {
    alert('Preencha seu nome e WhatsApp para continuar.');
    return;
  }

  const selectedService = document.querySelector('input[name="service"]:checked');
  const selectedProfessional = document.querySelector('input[name="professional"]:checked');
  const selectedTimeInput = document.querySelector('input[name="time"]:checked');
  const date = document.getElementById('clientDate').value;

  if (!selectedTimeInput) {
    alert('Selecione um horário disponível para continuar.');
    return;
  }

  const time = selectedTimeInput.value;

  if (!catalog) {
    await loadCatalog();
  }

  const serviceId = Number(selectedService?.dataset.serviceId);
  const professionalId = selectedProfessional?.dataset.professionalId ? Number(selectedProfessional.dataset.professionalId) : null;

  if (!serviceId) {
    alert('Não foi possível identificar o serviço. Atualize a página e tente novamente.');
    return;
  }

  const button = document.getElementById('confirmBooking');
  button.disabled = true;
  button.textContent = 'Enviando...';

  try {
    const payload = {
      client_name: name,
      phone,
      email,
      service_id: serviceId,
      professional_id: professionalId,
      start_at: `${date}T${time}:00`,
    };
    if (catalog?.unit_slug || unitSlug) {
      payload.unit_slug = catalog?.unit_slug || unitSlug;
    }

    const response = await fetch('/api/public/bookings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Não foi possível solicitar o agendamento.');

    document.querySelectorAll('.booking-step').forEach(s => s.classList.add('hidden'));
    document.querySelector('.booking-progress').classList.add('hidden');
    document.getElementById('successSummary').innerHTML = `
      <b>Cliente:</b> ${escapeHtml(name)}<br>
      <b>Serviço:</b> ${escapeHtml(selectedService.value)}<br>
      <b>Profissional:</b> ${escapeHtml(selectedProfessional.value)}<br>
      <b>Data:</b> ${escapeHtml(date)} às ${escapeHtml(time)}<br>
      <b>Status:</b> Aguardando confirmação
    `;
    document.getElementById('bookingSuccess').classList.remove('hidden');
  } catch (e) {
    alert(e.message);
  } finally {
    button.disabled = false;
    button.textContent = 'Confirmar agendamento';
  }
});

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[c]));
}

prefillClientFromUrl();
loadCatalog();