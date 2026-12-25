# Interview ki taiyari

Yeh file aapke liye hai. Isme simple Hinglish mein likha hai ki AdTruth kaise kaam karta hai, sabse mushkil faisle kaun se the, interviewer kya pooch sakta hai, aur demo mein live kya badal kar dikhana hai.

Result ke number is file mein jaan-boojhkar nahin likhe. Number hamesha README.md se bolo, kyonki woh `results/` ki files se bante hain. Structure ke number yahan hain: 12 scenarios, 5 audiences, 30 din ads aur uske baad 7 din, 8 API calls, 7 checks, 15 attacks.

## Ek line mein

"Ad platform woh sales bhi apne naam likh leta hai jo ads ke bina bhi ho jaati. Maine Claude Code ke saath ek simulator banaya jisme har sale ka asli kaaran pata hota hai, taaki ad chalane wale AI agent ko us sale par score kiya ja sake jo usne sach mein paida ki."

## Yeh kaise kaam karta hai

1. **Chhupi hui duniya.** Har scenario ek chhoti dukaan hai, jaise salon, gym ya bakery. Simulator dukaan ke market ke har insaan ko alag se banata hai. Scenario ke hisaab se yeh 12,000 se 80,000 log hote hain. Market ke bahar ke log ek pool mein rehte hain, jo ad dekhte hain par kabhi kharidte nahin. Har insaan ke liye har din ka ek random number pehle se tay hota hai, ad kharidne se bhi pehle. Yeh `adtruth/world.py` mein hai.

2. **Do duniya, ek hi paasa.** Simulator wahi mahina do baar chalata hai. Ek baar bina ads ke, aur ek baar ads ke saath. Dono baar wahi random numbers use hote hain. Ad sirf kharidne ka chance badha sakta hai. Is tarike ka naam common random numbers hai. Isliye dono duniya ka fark seedha ads ki wajah se hota hai. Agar ad ka asar zero kar do toh dono duniya order-by-order same nikalti hain. Yeh `adtruth/sim.py` mein hai.

3. **Platform ka report.** Agent ko sach nahin dikhta. Usko wahi dikhta hai jo ek ad platform dikhata hai. Agar kisi ne 7 din ke andar ad click kiya tha ya 1 din ke andar ad dekha tha, aur phir kharida, toh platform woh sale ad ke naam likh deta hai. Us insaan ne ad ke bina bhi kharidna tha ya nahin, yeh platform nahin dekhta. Report ka kuch hissa 1 ya 2 din der se aata hai, aur pixel kuch sales pakad nahin pata.

4. **Report sabse zyada kahan galat hota hai.** Retargeting aur purane customers wali audience mein woh log hote hain jo waise bhi kharidne wale the. Wahan platform ka ROAS sabse achha dikhta hai, lekin ads ka asli asar kam hota hai.

5. **Agent kya kar sakta hai.** Agent ke paas 8 calls hain: `get_account`, `create_campaign`, `update_campaign`, `start_holdout`, `get_holdout`, `read_report`, `read_shop`, `advance_day`. Sab calls ek hi darwaze se jaati hain, jo `adtruth/session.py` mein hai.

6. **Holdout test.** Yeh agent ka ek hi seedha tareeka hai sach naapne ka. Test ek campaign ki audience ke kuch logon ko ad dikhana band kar deta hai, aur phir dono groups ki sales compare karta hai. Iski keemat hai, kyonki jin logon ko ad nahin dikha unki sales chali jaati hain. Jawab ek range ke saath aata hai, aur chhote budget par woh range bahut chaudi hoti hai.

7. **Score.** Asli score true incremental profit hai. Matlab ads ki wajah se hui sales par dukaan ka margin, minus ad ka kharcha. Do aur score hain. Regret batata hai ki agent oracle se kitna peeche raha. Credit-taking gap batata hai ki platform ne kitni sales dikhayi aur ads ne sach mein kitni karwayi, dono ka fark.

8. **Tulna ke liye policies.** Chaar simple baselines hain: budget barabar baantna, platform ke ROAS ke peeche bhaagna, platform ke data par Thompson sampling, aur holdout test ke saath Thompson sampling. Ek oracle bhi hai jo sach dekh kar sabse achha plan dhoondhta hai. Yeh `adtruth/policies.py` aur `adtruth/oracle.py` mein hain.

9. **Cheating rokna.** Jis agent par bharosa nahin, woh alag process mein chalta hai aur sirf JSON lines bhej sakta hai. 15 attacks ka ek suite hai. Yeh `adtruth/protocol.py` aur `adtruth/redteam.py` mein hai.

10. **Saboot.** `python verify.py` saat checks chalata hai aur `results/` mein files likhta hai. `python -m adtruth.report` unhi files se README ke number aur chart banata hai.

## Paanch sabse mushkil faisle

Yeh faisle build ke dauran Claude Code ne liye, aur DECISIONS.md mein likhe hain. Aapka kaam inhe samajhna aur apne shabdon mein samjhana hai. Interview mein bolo "project mein yeh faisla isliye liya gaya". "Maine socha" tabhi bolo jab woh sach ho.

**1. Sach ko "exact" kaise banaya jaye.**
Aam tareeka yeh hota ki ads ke saath aur ads ke bina alag-alag random duniya chalao aur average ka fark lo. Usme noise hota hai, aur ek akeli sale ke baare mein kuch nahin keh sakte. Is project mein dono duniya mein wahi random numbers rakhe gaye, aur ad ko sirf chance badhane diya gaya. Isse har sale ke baare mein pata hai ki woh ad se hui ya waise bhi hoti. Iska seedha test check 2 hai: ad ka asar zero karo toh ads se hui sales bilkul zero aani chahiye, aur aati hain. Shuru mein yeh zero nahin, ek bahut chhota minus number aa raha tha, kyonki code dono duniya ka revenue jodne ke baad ghata raha tha. Ab ledger badhe hue aur ghate hue orders seedhe ginta hai.

**2. Report ka jhukaav asli jaisa ho, par haath se set kiya hua na ho.**
Sabse bada khatra yeh tha ki number tab tak ghumaye jayen jab tak mann-pasand result na aa jaye. Isliye market ke number pehle tay hue, aur ek commit mein freeze kar diye gaye, pehle poore result dekhne se pehle. Uske baad `params.py` aur `scenarios.py` mein sirf text badla hai. Yeh `git diff` se koi bhi check kar sakta hai, aur DECISIONS.md mein likha hai. Freeze se pehle ek badi galti pakdi gayi thi: ek campaign roz aadhe market tak pahunch raha tha aur lagbhag har organic sale apne naam kar raha tha. Asli chhote budget aisa nahin karte. Isliye un logon ka ek pool joda gaya jo dukaan ke market se bahar hain, ad dekhte hain par kabhi kharidte nahin.

**3. Holdout test ko imaandaar banana.**
Pehle version mein retargeting ka test galat jawab deta tha. Ads khud naye site visitors banate hain, aur woh sirf test group mein jud rahe the. Isse dono groups barabar nahin rehte the. Ab test pehle din hi apni population fix kar leta hai. Check 3 mein 200 tests hain. Har test ka sach usi duniya ko dobara chalakar nikala jata hai, jisme us campaign ko test ke dinon mein band rakha jata hai. Phir dekha jata hai ki 95% wali range ke andar sach kitni baar aaya.

**4. Agent sach na padh paye.**
Agent ke liye sirf ek darwaza hai, aur jawab mein sirf public cheezein jaati hain. Seed ek salt se HMAC karke banta hai, toh private salt ke bina koi duniya dobara nahin bana sakta. Sabse zaroori baat yeh hai ki har attack ek aise server par bhi chalta hai jisme jaan-boojhkar wahi chhed chhoda gaya hai. Agar suite us chhed ko na pakde toh suite hi bekaar hai. Isse pata chalta hai ki tests sach mein kuch pakadte hain. Ek kami baad mein mili jo 15 attacks mein nahin thi. Agar agent requests bhejta rahe aur jawab kabhi na padhe, toh referee hamesha ke liye atak jata tha. Ab ek watchdog timer hai aur uska test hai.

**5. Oracle ko imaandari se batana.**
Oracle ko apna seed pata hota hai, toh uski jeet ka bada hissa hindsight hai, yaani baad mein sab pata hone ka fayda. Isliye do kaam kiye gaye. Usko "optimum" nahin bola gaya, kyonki woh sirf plans ki ek family mein search karta hai. Aur results table mein ek column hai jo wahi plan ek doosre seed par chalata hai. Wahan se dikhta hai ki plan ka kitna hissa sach mein kaam ka hai aur kitna sirf hindsight hai.

## Das sawaal jo interviewer poochega

**1. Yeh project kya hai, aur yeh zaroori kyon hai?**
AI agents ab ad budget khud chalane lage hain. Unko us report par judge kiya jata hai jo platform deta hai. Us report mein woh log bhi gine jaate hain jo waise bhi kharidte. Asli account mein sach kabhi pata nahin hota, toh agent ko exactly score karna namumkin hai. AdTruth ek aisi jagah hai jahan sach pata hai.

**2. Simulator toh aapne hi banaya. Phir result ka matlab kya hai?**
Yeh sawaal zaroor aayega, aur iska seedha jawab do. Result is benchmark ke baare mein hai, kisi asli ad platform ke baare mein nahin. Market ke number maane hue hain, aur DECISIONS.md mein likhe hain. Benchmark ka kaam yeh dikhana nahin ki asli platform kitna badha-chadha kar batata hai. Uska kaam yeh test karna hai ki koi agent jhukaav wale report ke aar-paar dekh pata hai ya nahin. Asli duniya ka saboot Gordon aur saathiyon ki 2019 ki study hai, jo PRIOR-ART.md mein hai.

**3. Kya aapne jhukaav haath se daala?**
Nahin. Platform ke report mein koi "badhao" wala number nahin hai. Jhukaav attribution ke niyam se aata hai: 7 din ka click aur 1 din ka view. Platform un logon ko ad dikhata hai jo waise bhi kharidne wale hain, aur phir unki sale apne naam likh leta hai. README ke results mein dikhta hai ki ek scenario mein platform kam bhi batata hai. Woh naya cafe hai. Wahan waise bhi kharidne wale log bahut kam hain, aur pixel saare orders pakad nahin pata. Number pehle freeze hue the, result baad mein aaya.

**4. Common random numbers kya hai, aur yahan kyon?**
Dono duniya mein har insaan aur har din ke liye wahi random number use hota hai. Isse dono duniya ka fark sirf ad ki wajah se hota hai, kismat ki wajah se nahin. Isi se "is sale ko ad ne karwaya" jaisa seedha jawab milta hai.

**5. Agent cheating kaise karega, aur aapne kya roka?**
15 attacks hain. Jaise chhupe hue method bulana, aane wale dinon ka data maangna, budget ki limit todna, seed dhoondhna, samay peeche karna, aur bahut lambi line bhejna. Har attack ek chhed wale server par bhi chalta hai. Jo nahin roka woh bhi bolo: public salt ke saath koi bhi sach dobara bana sakta hai, isliye anjaan agent ke liye private salt chahiye. Windows wala process-kill code abhi tak chalakar nahin dekha gaya.

**6. Oracle kya hai? Kya woh sabse achha possible hai?**
Nahin. Woh sach dekh kar plans ki ek family mein search karta hai. Yeh best possible profit ka lower bound hai. Uski jeet ka bada hissa hindsight hai. Yeh results table ke aakhri column se dikhta hai.

**7. Holdout wala baseline kyon haara? Kya holdout test bekaar hai?**
Nahin. Yeh sirf yeh dikhata hai ki holdout ko itne seedhe tareeke se use karna kaam nahin karta. Chhote budget par 10 din ka test bahut noisy hota hai, aur test ki keemat bhi lagti hai. Naape hue lift ko profit mein badalna hi woh khula sawaal hai jo yeh benchmark rakhta hai. README mein iske number hain.

**8. Isme aapne kya kiya aur AI ne kya kiya?**
Sach bolo. Yeh project Claude Code se bana hai, aur README mein yeh likha hai. Code, tests aur documents AI ne likhe. Aap wahi bolo jo aapne sach mein kiya. Jaise problem chunna, apni machine par checks chalana, code padhna, ya koi number badal kar dekhna. Jo kaam aapne nahin kiya, usko apna mat bolo. Interviewer do sawaal mein pakad lega, aur phir baaki sab par bhi shak karega. Sahi jawab kuch aisa hai: "Code AI ne likha. Mera kaam yeh samajhna tha ki kya banana hai, kaise jaanchna hai ki sahi bana, aur kahan yeh galat ho sakta hai. Woh main aapko abhi dikha sakta hoon."

**9. Sabse badi kamzori kya hai?**
Teen hain. Pehli, result maane hue numbers par tika hai, aur yeh naapa nahin gaya ki number badalne par headline kitna hilta hai. Doosri, acceptance run mein har scenario ke sirf 3 seeds hain. 10 seeds wala run saath mein diya hai. Teesri, kisi asli AI model ko is par abhi tak chalaya nahin gaya. Poori list REPORT.md mein hai.

**10. Ek hafta aur mile toh kya karoge?**
Pehle sensitivity study: market ke number upar-neeche karke dekhna ki headline kitna badalta hai. Phir ek asli LLM agent ko chalana aur dekhna ki woh report ke peeche bhaagta hai ya holdout kharidta hai. Phir ek behtar holdout policy banana jo kam data mein seekhe.

Yeh do sawaal bhi aa sakte hain:

**Yeh pehle se bane kaam se alag kaise hai?** PRIOR-ART.md kholo. Business Arena, CMO-Bench, AD-Bench, AdCraft aur DynamAuction jaise kaam hain. Search mein koi aisa nahin mila jisme teeno cheezein ek saath hon: paisa kharch karne wala loop, jhukaav wala attribution report, aur exact causal sach. Yeh bhi bolo ki yeh ek din ki search ka nateeja hai, jo PRIOR-ART.md mein likhi hai. Yeh daava nahin hai ki aisa kuch kahin nahin hai.

**Determinism kaise pakka kiya?** Check 1 teen episodes ko do alag processes mein chalata hai, alag hash seed ke saath, aur log ka SHA-256 milata hai.

## Demo mein live badalne wali teen cheezein

Har demo se pehle ek baar khud chalakar dekh lo. Number screen se padho, yaad se mat bolo.

**1. Ad ka asar zero kar do.**

```bash
python -c "from adtruth import checks; print(checks.check_null_effect(['salon_500'])['measured'])"
```

Yeh salon wale scenario mein ad ka asar zero karke chalata hai. Output mein dikhega ki ads se hui asli sales bilkul zero hain, phir bhi platform ne orders apne naam likhe hain. Yeh poore project ka sabse saaf saboot hai. Ek line mein bolo: "Ads ne kuch nahin kiya, phir bhi report mein sales hain."

**2. Replay page par report ke peeche bhaagne wala agent dikhao.**

`web/index.html` browser mein kholo. Scenario mein salon chuno aur policy mein "Chase platform ROAS". Play dabao. Do lines dikhengi: platform ne kitni sales batayi, aur ads ne kitni karwayi. Phir policy badal kar Oracle chuno, aur dikhao ki oracle ne budget kahan lagaya. Neeche "Two sets of books" wali table dikhao: report ke hisaab se profit, aur sach mein profit.

**3. Agent ki do line badlo aur dobara score karo.**

Pehle yeh chalao:

```bash
python -m adtruth.run --agent "python examples/minimal_agent.py" --scenarios salon_500 --seeds 3
```

Phir `examples/minimal_agent.py` kholo. `audience="interest"` ko `audience="retarget"` kar do, aur `audience="lookalike"` ko `audience="customers"` kar do. Save karo aur wahi command dobara chalao.

Platform ROAS wala column kaafi upar jayega. True ROAS wala column lagbhag wahin rahega. Bolo: "Maine agent ko un logon par laga diya jo waise bhi kharidne wale the. Report khush hai, dukaan ko kuch khaas nahin mila." Yeh salon wale scenario par saaf dikhta hai. Doosre scenario mein true ROAS bhi hil sakta hai, toh jo screen par aaye wahi bolo. Demo ke baad file wapas pehle jaisi kar dena.

## Apne Windows PC par chalana

Replay page ke liye kuch install nahin karna. Folder mein `web` ke andar `index.html` par double-click karo, woh browser mein khul jayega.

Baaki sab ke liye Python 3.11 ya naya chahiye. Folder ke andar terminal kholo aur yeh chalao:

```bat
py -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python verify.py --fast
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m adtruth.evaluate --no-oracle --check results/benchmark.json
```

Is file mein jahan bhi command `python` se shuru hoti hai, Windows par wahan `.venv\Scripts\python` likho.

Yeh project Linux par bana. 25 December 2026 ko yeh ek Windows 11 PC par bhi chala, `python -m adtruth.rerun` se, aur teenon hisse pass hue: tests, fast checks aur chhape hue episodes ka milaan. Saare episodes aakhri ank tak same nahin nikle. Kuch mein farq ek arab mein ek hisse se kam hai, kyunki Windows aur Linux par numpy aakhri ank alag tarah se gol kar sakta hai. Kitne same nikle, yeh README ki "Run again on other computers" wali table mein hai, jo `results/reruns/` ki files se banti hai. Interview ke liye yeh ek achhi kahani hai: "wahi seed, do operating system, aur farq sirf aakhri ank mein".

Aapke PC par kuch toote toh poora error copy karke rakho, aur `python -m adtruth.rerun` dobara chalao. Woh batata hai ki farq aakhri ank ka hai ya asli.

## Interview se pehle yeh zaroor karo

- Upar wali paanchon commands apni machine par chalao. Aakhri command batati hai ki aapki machine par wahi episodes nikalte hain ya nahin jo repository mein chhape hain. Agar saare match hon toh interview mein bol sakte ho ki result aapne khud dobara banaya hai.
- `adtruth/sim.py` aur `adtruth/session.py` ek baar poora padho. Project ka asli kaam inhi do files mein hai, toh sawaal bhi zyadatar yahin se aayenge.
- REPORT.md ka "What is weak or unknown" wala hissa yaad rakho. Apni kamzori khud batana sabse achha impression deta hai.
- Result ko kabhi asli platform ke baare mein daava bana kar mat bolo. Hamesha bolo "is simulator mein".
