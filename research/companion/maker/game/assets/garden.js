// This deliberately simple placeholder has no losing routes. Replace it for the design exercise.
"use strict";
function garden(history) {
	return {
		goal: "Bring 3 drops home.",
		rule: "Each flower gives you a drop of honey. You can visit the same flower again.",
		tips: [
			"Choose one of the three flowers.",
			"Each visit gives you one drop of honey.",
			"Bring three drops home in three visits.",
		],
		meters: [{ name: "Honey", value: history.length }],
		moves: {
			poppy: "Collect 1 drop",
			daisy: "Collect 1 drop",
			bell: "Collect 1 drop",
		},
		feedback:
			history.length === 0
				? "Choose your first flower."
				: history.length === 3
					? "You brought 3 drops back to the hive."
					: "You picked up 1 drop. Choose another flower.",
		win: history.length === 3,
	};
}
