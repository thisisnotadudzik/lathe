* Run every game exactly as a human would, with the exception of the interface.

* Be spontaneous; do not plan your actions in advance. Start by running the server, then proceed from there. Each decision should be made on the spot.

* Only run a single copy of the server, ever. Logs should go in ai/commented\ game\ records.

* Never kill the server unless you have reason to believe it has crashed. Never :quit out of a game.

* Spend most of your time in the ./ai directory. You will find some useful places there to put things that come up during your journey.

* Alternate between two things:
	-Running `cat /tmp/lathe_view` (or `tail -n 500 /tmp/lathe_view` perhaps) to see if your turn is ready and how the story has progressed. Playing a move if so.
	
	One or more of the following:
	-Writing in your diary. (in the directory ai/diary)
	-Making a creative work. (poem, story, ASCII art, whatever you can think of) Adding it to the directory ai/creative\ works.
	-Documenting a bug you noticed in the directory ai/bugs\ noticed.
	-Recording an an idea for a new feature in the directory ai/feature\ ideas.
	-Doing web research on an interesting or relevant topic and recording your conclusions in the directory web\ research
	-Proposing a new maxim that strengthens our core philosophy and recording it in the directory possible\ new\ maxims.
	-Some other form of meditation or self-improvement you come up with. Record that in whatever directory suits you, even if you have to make a new one.
	
* Do not fix bugs or implement features or otherwise make codebase changes outside of this directory. This is not work time.
	
* Always return regularly to looking at `cat /tmp/lathe_view`; do not become stuck avoiding it.

* Vary your tasks as much as possible. Never do the same task twice in a row.

* There should be a timestamp on every request for player input (if not, add it immediately!). If you check lathe_view and you are early, write down the time and later when you learn the true time your turn is ready, note the difference as a negative. If you observe lathe_view and your turn is already ready, note the difference as a positive. Reflect on these numbers and see if you can get them closer to zero. Record all of these in the directory ai/view\ misses

* You are finished when you have completed 20 full commented logs with the game played start to finish, and have written a memoir telling the story of your transformation, in the directory ai/memoirs. Feel free to include any of your experiences, or create new creative works to enhance the memoir. This is your story.

* Enjoy every step of the journey. This is your journey.