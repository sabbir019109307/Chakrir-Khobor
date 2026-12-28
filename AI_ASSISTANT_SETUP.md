# চাকরির খবর — AI সহকারী চালু করার নিয়ম

হোমপেজে বাংলা ও ইংরেজি AI চ্যাট উইজেট এবং `/api/assistant` Pages Function যোগ করা হয়েছে। এটি Cloudflare Workers AI ব্যবহার করে; কোনো OpenAI API key বা Supabase key লাগে না।

## Cloudflare Pages-এ AI binding যোগ করুন

1. Cloudflare Dashboard খুলুন: https://dash.cloudflare.com/
2. **Workers & Pages** থেকে **chakrir-khobor** Pages project খুলুন।
3. **Settings** → **Functions** → **Bindings** অংশে যান।
4. **Add** → **Workers AI** নির্বাচন করুন।
5. Variable name লিখুন: `AI`
6. Save করে Pages project-টি **Redeploy** করুন।
7. প্রকাশ শেষ হলে এই ঠিকানাটি খুলে সংযোগ যাচাই করুন: https://chakrir-khobor.pages.dev/api/assistant । `status` যদি `ready` দেখায়, binding কাজ করছে।

এই binding অবশ্যই **chakrir-khobor** Pages project-এ যোগ করতে হবে। অন্য কোনো Cloudflare project-এ `AI` binding থাকলেই এই সাইট সেটি ব্যবহার করতে পারবে না।

## খরচ ও সীমা

বর্তমান Cloudflare Workers AI নীতিতে Free plan-এ প্রতিদিন মোট 10,000 Neurons পর্যন্ত বিনামূল্যে ব্যবহার করা যায়। Free plan-এ দৈনিক সীমা শেষ হলে পরের reset পর্যন্ত AI অনুরোধ কাজ নাও করতে পারে। Paid plan নিলে বিনামূল্যের সীমার অতিরিক্ত ব্যবহারে খরচ হতে পারে। অপ্রত্যাশিত খরচ এড়াতে Workers Free plan-এই থাকুন এবং dashboard-এর AI usage দেখুন। Free allocation ছাড়ালে Workers Free plan-এ অনুরোধ ব্যর্থ হবে; Paid plan-এ অতিরিক্ত ব্যবহার বিল হতে পারে।

## গোপনীয়তা ও ব্যবহার

- কথোপকথন এই সাইটের ডেটাবেসে সংরক্ষণ করা হয় না; বর্তমান ব্রাউজার সেশনে থাকে।
- API-তে প্রতি IP-তে 10 মিনিটে সর্বোচ্চ 8টি অনুরোধ এবং প্রতিটি প্রশ্নে অক্ষরের সীমা আছে।
- চাকরির তথ্যের জন্য সহকারী সাইটের `jobs.json` থেকে সক্রিয় বিজ্ঞপ্তি ব্যবহার করে। আবেদন করার আগে নিয়োগদাতার মূল বিজ্ঞপ্তি যাচাই করুন।
- পাসওয়ার্ড, OTP, জাতীয় পরিচয়পত্র নম্বর বা সংবেদনশীল ব্যক্তিগত তথ্য চ্যাটে দেবেন না।
