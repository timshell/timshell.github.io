const filters = document.querySelector('.filters');
const buttons = filters.querySelectorAll('button');
const essays = document.querySelectorAll('.archive-list li');

function filterEssays() {
    const topic = Array.from(buttons).find(button => button.dataset.topic === location.hash.slice(1))?.dataset.topic || 'all';
    let visible = 0;
    for (const button of buttons) {
        button.setAttribute('aria-pressed', String(button.dataset.topic === topic));
    }
    for (const essay of essays) {
        essay.hidden = topic !== 'all' && !essay.dataset.topics.split(' ').includes(topic);
        if (!essay.hidden) visible++;
    }
    document.querySelector('[role="status"]').textContent = visible + ' essays';
}

filters.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (button) location.hash = button.dataset.topic;
});
window.addEventListener('hashchange', filterEssays);
filterEssays();
filters.hidden = false;
