/**
 * SmartDay 2.0 — Artistic "Idea Constellation & Planner Motifs" Background
 * Renders subtle, calming floating geometric nodes, idea sparks, and soft
 * orbital arcs that adapt to Light and Dark themes without cluttering the UI.
 */

(function () {
    const canvas = document.getElementById('creativityCanvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');

    let width = (canvas.width = window.innerWidth);
    let height = (canvas.height = window.innerHeight);
    let mouse = { x: width * 0.5, y: height * 0.5 };

    const NODE_COUNT = 26;
    const nodes = [];

    function initNodes() {
        nodes.length = 0;
        for (let i = 0; i < NODE_COUNT; i++) {
            nodes.push({
                x: Math.random() * width,
                y: Math.random() * height,
                vx: (Math.random() - 0.5) * 0.28,
                vy: (Math.random() - 0.5) * 0.28,
                r: Math.random() * 2.5 + 1.5,
                phase: Math.random() * Math.PI * 2,
                isSpark: i % 5 === 0
            });
        }
    }

    window.addEventListener('resize', () => {
        width = canvas.width = window.innerWidth;
        height = canvas.height = window.innerHeight;
        initNodes();
    });

    window.addEventListener('mousemove', (e) => {
        mouse.x = e.clientX;
        mouse.y = e.clientY;
    });

    function isDark() {
        return document.documentElement.classList.contains('dark');
    }

    function draw() {
        ctx.clearRect(0, 0, width, height);
        const dark = isDark();

        // Soft ambient gradient orbs (planner creativity glow)
        const orb1 = ctx.createRadialGradient(width * 0.85, height * 0.15, 10, width * 0.85, height * 0.15, 380);
        orb1.addColorStop(0, dark ? 'rgba(99, 102, 241, 0.12)' : 'rgba(99, 102, 241, 0.08)');
        orb1.addColorStop(1, 'rgba(99, 102, 241, 0)');
        ctx.fillStyle = orb1;
        ctx.fillRect(0, 0, width, height);

        const orb2 = ctx.createRadialGradient(width * 0.2, height * 0.85, 10, width * 0.2, height * 0.85, 340);
        orb2.addColorStop(0, dark ? 'rgba(16, 185, 129, 0.08)' : 'rgba(139, 92, 246, 0.07)');
        orb2.addColorStop(1, 'rgba(16, 185, 129, 0)');
        ctx.fillStyle = orb2;
        ctx.fillRect(0, 0, width, height);

        // Update & draw constellation nodes
        const lineBase = dark ? '129, 140, 248' : '99, 102, 241';
        const sparkColor = dark ? 'rgba(250, 204, 21, 0.45)' : 'rgba(245, 158, 11, 0.45)';

        for (let i = 0; i < nodes.length; i++) {
            const n = nodes[i];
            n.x += n.vx;
            n.y += n.vy;
            n.phase += 0.015;

            if (n.x < 0 || n.x > width) n.vx *= -1;
            if (n.y < 0 || n.y > height) n.vy *= -1;

            // Gentle attraction away from cursor so it feels alive
            const dxm = n.x - mouse.x;
            const dym = n.y - mouse.y;
            const distM = Math.hypot(dxm, dym);
            if (distM < 130 && distM > 0) {
                n.x += (dxm / distM) * 0.35;
                n.y += (dym / distM) * 0.35;
            }

            // Connect nearby nodes
            for (let j = i + 1; j < nodes.length; j++) {
                const m = nodes[j];
                const dist = Math.hypot(n.x - m.x, n.y - m.y);
                if (dist < 155) {
                    const alpha = (1 - dist / 155) * (dark ? 0.14 : 0.11);
                    ctx.strokeStyle = `rgba(${lineBase}, ${alpha})`;
                    ctx.lineWidth = 1;
                    ctx.beginPath();
                    ctx.moveTo(n.x, n.y);
                    ctx.lineTo(m.x, m.y);
                    ctx.stroke();
                }
            }

            // Draw node or 4-point idea spark
            const pulse = 0.7 + 0.3 * Math.sin(n.phase);
            if (n.isSpark) {
                ctx.fillStyle = sparkColor;
                const s = n.r * 2.1 * pulse;
                ctx.beginPath();
                ctx.moveTo(n.x, n.y - s);
                ctx.quadraticCurveTo(n.x, n.y, n.x + s, n.y);
                ctx.quadraticCurveTo(n.x, n.y, n.x, n.y + s);
                ctx.quadraticCurveTo(n.x, n.y, n.x - s, n.y);
                ctx.quadraticCurveTo(n.x, n.y, n.x, n.y - s);
                ctx.fill();
            } else {
                ctx.fillStyle = `rgba(${lineBase}, ${(dark ? 0.35 : 0.25) * pulse})`;
                ctx.beginPath();
                ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
                ctx.fill();
            }
        }

        requestAnimationFrame(draw);
    }

    initNodes();
    draw();
})();
