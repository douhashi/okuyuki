---
name: character-design
description: Decides who a character is together with the user, by asking questions about the role, personality, behavior, appearance and motions, and writes the character profile (docs/business/<name>.md). Use it when there is only a vague idea and no design sheets yet, and also to change an existing profile. Create a character, think up an avatar, decide the personality or the look, write or fix a character profile
argument-hint: "[name]"
---

# Deciding a character

The output is the character profile, `docs/business/<name>.md`. The source of truth is [`character-design.md`](../../docs/character-design.md). First read its Approach, Overview, 1 to 4, 6 and [Character profile format](../../docs/character-design.md#character-profile-format), and follow them. This skill has only the way to talk with the user and the order.
Answer the user in the language the user uses. Do not make design sheets or models here.

## How to ask

- **Ask about one topic at a time, with 1 to 3 questions.** Do not hand over the tables to fill in. Take what the user already said as answered, and do not ask it again.
- Ask in everyday words, and let the user answer in everyday words. Turning "calm" into seconds and heights is your job: propose the values, and check that the user pictures the same person.
- **When the user cannot answer, offer 3 choices that lead to clearly different characters**, made from what has been decided so far. Say which one you recommend and why. A different answer, or a mix, is always fine.
- When the user leaves something to you, decide it, say what you decided and why, and get a yes. If the user leaves everything to you, write the whole section as a draft and ask what feels wrong.
- If two answers contradict each other, or something will be hard to make, say so and propose a way out. The user decides.
- If the idea is based on an existing work or a real person, ask whether the user has the rights. Without them, keep only the general impression, and make a different person.

## 1. Look at what is there

1. If the `ningyo` command is not found, or this folder is not a project (`ningyo doctor`), open `ningyo:project-setup`, complete it up to the initialization, and come back.
2. Read the other profiles in `docs/business/`, the requirements of the consuming app in `docs/development/pipeline.md`, and the materials the user gave you.
3. If the profile of this character already exists, go to [Changing an existing profile](#changing-an-existing-profile).
4. Start with one open question: what kind of character the user wants, and what it is for. Decide the folder name (lowercase letters, digits and hyphens) and the display name before you write the file.

## 2. Decide the person

1. Decide the role, the persona and the behavior, in this order. After each one, show in a few lines what was decided, and write it into the profile, so that nothing is lost if the talk stops partway.
2. Do the checks in the procedure yourself: replace the name with another character's name, and compare the behavior with every existing character. If a check fails, propose a change.
3. **Ask for confirmation of the person.** Show the role, the persona, the behavior and what they never do, and separate what the user said from what you decided. Do not go on until the user approves. Record the approval and its date in "Production notes".

## 3. Decide the appearance and the motions

1. Decide the appearance, body part by body part, from the person you decided. Offer looks that come from the role and the persona, each with its reason. Also decide the body height and how many heads tall the figure is, including the hair.
2. Make the motion table. Let the user choose where it shows the character most, such as the greeting and the hand habit, and propose the rest yourself.
3. Show the appearance and the motions together, and get a yes.

## 4. Write and check

1. Write the profile. The contents may be in the user's language, but **keep the headings, the role names, the expression names and `none` exactly as in the format**, because the tools read them.
2. Open the finished file and check it from the top against [Character profile format](../../docs/character-design.md#character-profile-format), the format of the table in [6. Motion design](../../docs/character-design.md#6-motion-design), and the first 2 conditions of [Before the next stage of work](../../docs/character-design.md#before-the-next-stage-of-work). Leave no blank and no "to be decided" in the first 5 sections.
3. Show the user where the file is, and list what you decided on the user's behalf.

## Changing an existing profile

1. Ask what to change and why, and change only that. Before you write, show the old and the new text side by side.
2. Look for what the change breaks: other sections of the profile, the design sheets, `motions.json`, and models that point to this profile. List what no longer agrees. Do not fix anything outside the profile here.
3. If the persona or the behavior changes, ask for confirmation of the person again, as in 2.
4. Do the checks in 4.
