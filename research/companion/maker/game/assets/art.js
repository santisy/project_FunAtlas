/* Shared hand-drawn vector pieces. No network or external image requests. */
"use strict";
const GardenArt = (() => {
	const ink = "#292442";
	const symbol = (body, frame = "0 0 200 180") =>
		'<svg aria-hidden="true" focusable="false" viewBox="' +
		frame +
		'" xmlns="http://www.w3.org/2000/svg" fill="none" stroke-linecap="round" stroke-linejoin="round">' +
		body +
		"</svg>";
	const bee = symbol(
		`
  <path d="M-6 148C38 155 74 117 43 123C16 127 61 175 90 136" stroke="#3e544f" stroke-dasharray="6 9" stroke-width="3"/>
  <g stroke="${ink}" stroke-width="5">
   <path d="M103 80C57 85 17 51 32 32C52 7 87 48 103 80Z" fill="#91dfeb"/>
   <path d="M112 80C68 63 44 16 74 10C103 4 117 56 112 80Z" fill="#e2fdff"/>
   <path d="M87 26Q95 33 98 46M44 42Q48 51 57 54" stroke="white"/>
   <g transform="rotate(-12 125 102)">
    <path d="M85 113L51 131L82 136" fill="${ink}"/>
    <path d="M159 70Q156 42 170 35M139 65Q131 42 119 39"/>
    <circle cx="117" cy="38" r="5" fill="${ink}"/><circle cx="172" cy="34" r="5" fill="${ink}"/>
    <path d="M68 112C65 77 107 50 149 58S197 114 173 133C140 160 70 159 68 112Z" fill="#ffce36"/>
    <path d="M75 126Q115 151 180 117Q166 144 126 147Q85 149 75 126" stroke="none" fill="#ff9b24"/>
    <path d="M93 72C80 95 87 128 110 147L91 143C68 125 62 98 93 72ZM128 59C106 80 111 118 138 146L120 149Q77 111 108 62Z" stroke="none" fill="${ink}"/>
    <ellipse cx="141" cy="92" rx="4" ry="7" fill="${ink}"/><ellipse cx="175" cy="88" rx="4" ry="7" fill="${ink}"/>
    <path d="M151 105Q159 117 168 104" stroke-width="4"/>
    <path d="M134 108L141 107M176 102L181 101" stroke="#ff8672" stroke-width="8"/>
    <path d="M101 143L93 155M124 146L120 160M158 138L166 149"/>
   </g>
  </g>`,
		"0 0 207 180",
	);
	const flower = (id) => {
		const { petals, color, shadow, center, tilt } = {
			poppy: {
				petals: 5,
				color: "#fc654a",
				shadow: "#d83851",
				center: "#4f314a",
				tilt: -11,
			},
			daisy: {
				petals: 9,
				color: "#fffdf5",
				shadow: "#fed599",
				center: "#ffb728",
				tilt: 8,
			},
			bell: {
				petals: 6,
				color: "#9486ff",
				shadow: "#7054be",
				center: "#ffe28d",
				tilt: -9,
			},
		}[id];
		const shape =
			id === "poppy"
				? "M-17 -6C-45 -31 -43 -60 -13 -58Q0 -70 16 -58C42 -63 42 -26 17 -4Z"
				: id === "daisy"
					? "M-7 -13C-26 -56 -3 -75 9 -58Q23 -42 7 -11Z"
					: "M-13 -8Q-28 -26 -26 -48L-12 -43L-2 -65L10 -44L24 -51Q27 -17 11 -7Z";
		const ring = Array.from(
			{ length: petals },
			(_, i) => `<g transform="rotate(${(360 * i) / petals})">
      <path d="${shape}" fill="${color}"/>
      <path d="M-8 -15L0 -38L8 -15Z" stroke="none" fill="${shadow}"/>
      <path d="M-5 -47L-4 -49" stroke="#fff" stroke-opacity=".48" stroke-width="6"/>
    </g>`,
		).join("");
		return symbol(`
      <g stroke="${ink}" stroke-width="4">
        <path d="M99 163Q99 108 ${100 + tilt} 91" stroke-width="12"/>
        <path d="M99 163Q99 108 ${100 + tilt} 91" stroke-width="5" stroke="#2aa881"/>
        <path d="M98 162C98 127 67 125 40 126C44 145 58 167 98 162Z" fill="#5ecb8c"/>
        <path d="M103 160Q118 117 159 120Q153 162 103 160Z" fill="#2cab86"/>
        <path d="M65 141L89 155M140 136L116 152" stroke-width="3"/>
        <g transform="translate(${100 + tilt / 2} 77) rotate(${tilt})">
          ${ring}<circle r="22" fill="${center}"/>
          <g fill="${id === "poppy" ? "#ffd057" : "#b65a3a"}" stroke="none">
          <circle cx="-8" cy="-6" r="3.3"/><circle cx="7" cy="-7" r="3.3"/>
          <circle cx="0" cy="5" r="3.3"/><circle cx="10" cy="6" r="2.5"/><circle cx="-10" cy="7" r="2.5"/>
          </g>
        </g>
      </g>
      <path d="M25 56L29 66L39 69L29 73L25 84L21 73L11 69L21 65Z M168 23L171 31L179 34L171 37L168 45L165 37L157 34L165 31Z" fill="#fffefa" stroke="${ink}" stroke-width="2.6"/>`);
	};
	const cloud =
		'<path d="M0 32Q4 15 31 19C42 -9 78 -5 88 19Q118 12 128 33Z" fill="#fff9e9"/>';
	const tufts = Array.from({ length: 33 }, (_, i) => {
		const x = i * 51;
		const y = 128 + ((i * 49) % 77);
		return `<g transform="translate(${x} ${y}) rotate(${i % 2 ? 6 : -9})"><path d="M0 0L-7 -13M4 0L11 -19" stroke="#197d75" stroke-width="4"/>${i % 3 ? "" : '<path d="M4 4V-30" stroke="#197d75" stroke-width="4"/><circle cy="-30" cx="4" r="10" fill="#ffe69c"/><circle cx="4" cy="-30" r="5" fill="#ff9d47"/>'}</g>`;
	}).join("");
	const hills = symbol(
		`
    <path d="M0 8Q260 30 410 103C950 260 1197 8 1600 3V240H0Z" fill="#78caa0"/>
    <path d="M0 75Q250 40 550 165T1600 49V245H0Z" fill="#46b595"/>
    <path d="M0 124Q240 71 529 200T1600 109V245H0Z" fill="#309787"/>
    ${tufts}`,
		"0 0 1600 230",
	);
	const sky = symbol(
		`
    <g transform="translate(10 28) scale(1.6)">${cloud}</g>
    <g transform="translate(240 110) scale(1.15)">${cloud}</g>
    <g transform="translate(1290 24) scale(1.85)">${cloud}</g>
    <g transform="translate(1180 112)">${cloud}</g>`,
		"0 0 1600 180",
	);
	return { bee, flower, hills, sky };
})();
