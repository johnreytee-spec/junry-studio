# Junry Studio

1. **Lotto hints:** 3 video araw-araw. Random ang numbers, tugma sa susunod na PCSO draw. Nano Banana ang gumagawa ng larawan mo sa totoong lugar sa Cebu, Omni Flash ang nagpapagalaw at nagsasalita, ang app ang naglalagay ng numbers sa screen.
2. **Reel swap:** mag-paste ng Facebook Reel link (dashboard o Telegram), pumili ng avatar, at ang Higgsfield account mo ang magsa-swap.

Lahat ay dadaan sa Telegram. Approve = ipo-post. Reject = puwedeng i-Recreate. Walang napo-post nang walang approval.

## I-install sa Hostinger VPS

Docker Manager > Compose > Compose from URL, tapos ang address ng repo na ito. Kailangang tumatakbo ang Traefik project.
Bubukas ang app sa `https://junry-studio.<hostname ng VPS>`. Sa unang bukas, hihingin ang setup code na nasa log ng container, at ikaw ang gagawa ng password.

## I-setup

1. **Avatar:** mga litrato mo (markahan bilang lotto) at ang iba pang avatar.
2. **Start** habang Test mode. Libre at walang mapo-post.
3. **Higgsfield:** Settings > Ikonekta. Plan credits ang gagamitin.
4. **Gemini API key:** mula sa aistudio.google.com, naka-on ang billing. Hiwalay ito sa Google AI subscription.
5. **GPT-6.3 Astra (editor):** Settings > Ikonekta, tapos ilagay ang code sa ChatGPT. Plus plan mo ang gagamitin. Kung ayaw, i-on muna ang device code login sa ChatGPT security settings.
6. **Telegram:** bagong bot mula sa @BotFather, tapos i-send ang code.
7. **Buffer:** API key, tapos piliin ang page.
8. **Live.**

## Dapat malaman

- 4 hanggang 30 segundo lang ang Reel para sa swap. Hindi ito pinuputol ng app.
- Kapag ayaw ma-download ang mga Reel: `docker compose build --no-cache app && docker compose up -d`. Kung ayaw pa rin, i-upload ang video.
- Hindi na ipo-post ang hint kapag 10 minuto na lang bago ang draw.
- Limit: 2 larawan bawat lotto script, 8 video kada araw, 80 credits bawat gawa. Hihinto kapag tatlong sunod ang error.
- Nasa Docker volume na `junry-studio_data` ang mga larawan at keys. Huwag ibahagi.

Tests: `pip install -r requirements.txt pytest && pytest tests`
