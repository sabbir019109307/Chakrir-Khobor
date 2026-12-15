(()=> {
  const KEY='chakri-language';
  const dictionary={
    'একাধিক চাকরির অফার তুলনা':'Compare multiple job offers','সর্বোচ্চ ৩টি অফারের মাসিক বেতন, ভাতা ও কর্তন লিখুন। আপনার দেওয়া তথ্য ছাড়া অন্য কোনো বেতন-তথ্য ব্যবহার করা হয় না।':'Enter the monthly salary, allowances and deductions for up to three offers. No salary data other than what you enter is used.','অফার ১ — প্রতিষ্ঠানের নাম':'Offer 1 — Employer name','অফার ২ — প্রতিষ্ঠানের নাম':'Offer 2 — Employer name','অফার ৩ — প্রতিষ্ঠানের নাম':'Offer 3 — Employer name','অফার ১ — মূল বেতন (টাকা)':'Offer 1 — Base salary (BDT)','অফার ২ — মূল বেতন (টাকা)':'Offer 2 — Base salary (BDT)','অফার ৩ — মূল বেতন (টাকা)':'Offer 3 — Base salary (BDT)','অফার ১ — ভাতা':'Offer 1 — Allowance','অফার ২ — ভাতা':'Offer 2 — Allowance','অফার ৩ — ভাতা':'Offer 3 — Allowance','অফার ১ — কর্তন':'Offer 1 — Deductions','অফার ২ — কর্তন':'Offer 2 — Deductions','অফার ৩ — কর্তন':'Offer 3 — Deductions','অফার তুলনা করুন':'Compare offers','প্রতিটি অফারের বেতন ও কর্তনের অঙ্ক সঠিকভাবে লিখুন।':'Enter valid salary and deduction amounts for each offer.','তুলনার জন্য অন্তত একটি অফারের বেতন লিখুন।':'Enter at least one offer salary to compare.','প্রতিষ্ঠান A':'Employer A','প্রতিষ্ঠান B':'Employer B','প্রতিষ্ঠান C':'Employer C',
    'আমার আবেদন ট্র্যাকার':'My application tracker','সহজ CV Builder':'Simple CV Builder','চাকরির প্রস্তুতি Skill Test':'Job preparation skill test','বেতন তথ্য ও তুলনা':'Salary details and calculator','আবেদনটি এই ডিভাইসে সংরক্ষিত হয়েছে':'Application saved on this device','CV তৈরি করুন':'Build your CV','বেতন হিসাব':'Salary calculator',
    'চাকরির খবর':'Chakrir Khobor','← হোম':'← Home','← মূল ওয়েবসাইট':'← Main website',
    'আবেদন ট্র্যাকার':'Application tracker','আমার আবেদন ট্র্যাকার':'My application tracker',
    'যেসব চাকরিতে আবেদন করেছেন, সেগুলোর অবস্থা ও পরীক্ষার তারিখ গুছিয়ে রাখুন। তথ্য এই ডিভাইসের ব্রাউজারেই থাকবে; অ্যাকাউন্টে সিঙ্ক হবে না।':'Keep track of application statuses and exam dates. Data stays in this browser on this device and is not synced to an account.',
    'পদের নাম *':'Job title *','প্রতিষ্ঠানের নাম':'Organisation','আবেদনের তারিখ':'Date applied','আবেদনের অবস্থা':'Application status',
    'আবেদন করা হয়েছে':'Applied','পরীক্ষার অপেক্ষায়':'Awaiting exam','পরীক্ষা সম্পন্ন':'Exam completed','নির্বাচিত':'Selected','বাতিল / প্রত্যাখ্যাত':'Rejected',
    'পরীক্ষার তারিখ':'Exam date','মূল বিজ্ঞপ্তির লিংক':'Original notice URL','নোট':'Notes',
    'প্রবেশপত্র, রোল নম্বর মনে রাখার জন্য ব্যক্তিগত নোট':'Private notes for your admit card or roll number',
    'আবেদন যোগ করুন':'Add application','আমার আবেদনসমূহ':'My applications','JSON ব্যাকআপ ডাউনলোড':'Download JSON backup',
    'এখনো কোনো আবেদন যোগ করা হয়নি।':'No applications have been added yet.','প্রতিষ্ঠান উল্লেখ নেই':'Organisation not specified',
    'আবেদন:':'Applied:','পরীক্ষা:':'Exam:','বিজ্ঞপ্তি খুলুন ↗':'Open notice ↗','মুছুন':'Delete',
    'এই আবেদনটি মুছে ফেলবেন?':'Delete this application?','আবেদনটি এই ডিভাইসে সংরক্ষিত হয়েছে।':'Application saved on this device.',
    'এই ডিভাইসে তথ্য সংরক্ষণ করা যাচ্ছে না। ব্রাউজারের স্টোরেজ অনুমতি পরীক্ষা করুন।':'Could not save data on this device. Check browser storage permissions.',
    'লিংক অবশ্যই HTTPS হতে হবে।':'The link must use HTTPS.',
    'CV তৈরি করুন':'Build your CV','সহজ CV Builder':'Simple CV builder',
    'তথ্য পূরণ করে একটি সাধারণ, পরিষ্কার CV তৈরি করুন। প্রিন্ট অপশন থেকে Save as PDF বেছে নিন। CV সার্ভারে পাঠানো হয় না।':'Fill in the details to create a simple, clean CV. Use Print and choose Save as PDF. Your CV is not sent to a server.',
    'পূর্ণ নাম *':'Full name *','ইমেইল':'Email','মোবাইল':'Phone','ঠিকানা':'Address','Career Objective':'Career objective',
    'শিক্ষাগত যোগ্যতা':'Education','প্রতিষ্ঠান, ডিগ্রি, পাশের বছর':'Institution, qualification and graduation year',
    'কাজের অভিজ্ঞতা':'Work experience','পদ, প্রতিষ্ঠান, সময়কাল ও দায়িত্ব':'Role, organisation, dates and responsibilities',
    'দক্ষতা':'Skills','MS Word, Excel, Communication...':'MS Word, Excel, communication...',
    'ভাষা ও অন্যান্য তথ্য':'Languages and additional information','CV Preview তৈরি করুন':'Create CV preview','PDF / প্রিন্ট':'PDF / Print',
    'আগে CV Preview তৈরি করুন।':'Create a CV preview first.','Additional Information':'Additional information',
    'স্কিল টেস্ট':'Skill test','চাকরির প্রস্তুতি Skill Test':'Job preparation skill test',
    'বাংলা, ইংরেজি, গণিত ও সাধারণ জ্ঞানের ছোট অনুশীলনী। এটি অনুশীলন পরীক্ষা—সরকারি নিয়োগ পরীক্ষার ফল নয়।':'Short practice questions in Bangla, English, maths and general knowledge. This is for practice only and is not an official recruitment exam.',
    'বিষয় নির্বাচন':'Choose a subject','সব বিষয়':'All subjects','বাংলা':'Bangla','গণিত':'Maths','সাধারণ জ্ঞান':'General knowledge',
    'প্রশ্নের সংখ্যা':'Number of questions','পরীক্ষা শুরু':'Start test','উত্তর জমা দিন':'Submit answers',
    'আপনার ফলাফল:':'Your score:','সঠিক উত্তর':'Correct answer','প্রশ্নের উত্তর দিন':'Please answer the questions.',
    '“অগ্নি” শব্দের সমার্থক কোনটি?':'Which word is a synonym for fire?','“সুশিক্ষা” শব্দের বিপরীত ভাব কোনটি?':'Which is the opposite of good education?','Choose the correct spelling.':'Choose the correct spelling.','What is the plural of “child”?':'What is the plural of “child”?','২৫০-এর ২০% কত?':'What is 20% of 250?','১২ × ৮ = কত?':'What is 12 × 8?','বাংলাদেশের জাতীয় ফুল কোনটি?':'What is the national flower of Bangladesh?','বাংলাদেশের স্বাধীনতা দিবস কবে?':'When is Bangladesh Independence Day?','এক ডজন সমান কতটি?':'How many items are in one dozen?','Opposite of “Increase” is—':'Opposite of “Increase” is—',
    'আগুন':'Fire','জল':'Water','বায়ু':'Air','মাটি':'Soil','জ্ঞান':'Knowledge','কুশিক্ষা':'Poor education','বিদ্যা':'Education','শিক্ষা':'Learning','Enviroment':'Enviroment','Environment':'Environment','Envirnment':'Envirnment','Envaironment':'Envaironment','Childs':'Childs','Childes':'Childes','Children':'Children','Childrens':'Childrens','২৫':'25','৫০':'50','৭৫':'75','১০০':'100','৮৬':'86','৯২':'92','৯৬':'96','১০৮':'108','গোলাপ':'Rose','শাপলা':'Water lily','জবা':'Hibiscus','বেলি':'Jasmine','১৬ ডিসেম্বর':'16 December','২১ ফেব্রুয়ারি':'21 February','২৬ মার্চ':'26 March','১৪ এপ্রিল':'14 April','১০':'10','১২':'12','১৪':'14','১৬':'16','Expand':'Expand','Grow':'Grow','Decrease':'Decrease','Improve':'Improve',
    'বেতন হিসাব':'Salary calculator','বেতন তথ্য ও তুলনা':'Salary details and calculator',
    'চাকরির বিজ্ঞপ্তিতে বেতন উল্লেখ না থাকলে নিজের হিসাব করতে পারবেন। নিচের হিসাবটি কেবল ব্যবহারকারীর দেওয়া অঙ্কের ওপর ভিত্তি করে—বাজারদরের নিশ্চয়তা নয়।':'Calculate a salary from figures you enter. This is only a calculation based on your inputs and is not a market salary estimate.',
    'পদের নাম':'Job title','মাসিক বেতন (টাকা)':'Monthly salary (BDT)','অতিরিক্ত ভাতা (টাকা)':'Additional allowance (BDT)','কর্তন (টাকা)':'Deductions (BDT)',
    'যেমন: ডাটা এন্ট্রি অপারেটর':'e.g. Data Entry Operator','যেমন: 18000':'e.g. 18000','হিসাব করুন':'Calculate',
    'সঠিক বেতন ও কর্তনের অঙ্ক লিখুন।':'Enter valid salary and deduction amounts.','মোট:':'Gross total:','টাকা':'BDT',
    'হাতে পাবেন:':'Estimated take-home:','/ মাস':'/ month','বেতন যাচাইয়ের পরামর্শ':'Salary verification tips',
    'নিয়োগ বিজ্ঞপ্তিতে বেতন, ভাতা ও কর্তনের শর্ত দেখুন।':'Check the salary, allowances and deduction terms in the vacancy notice.',
    'চাকরি গ্রহণের আগে লিখিত নিয়োগপত্র সংগ্রহ করুন।':'Get a written appointment letter before accepting a job.',
    'চাকরির জন্য অগ্রিম টাকা চাইলে সতর্ক থাকুন।':'Be cautious if anyone asks for advance payment to get a job.',
    'এখানে দেখানো অঙ্ক কোনো প্রতিষ্ঠানের যাচাইকৃত বেতন-তথ্য নয়।':'Figures shown here are not verified salary data from any employer.',
    'আবেদন ট্র্যাকার খুলুন':'Open application tracker','হোম':'Home','ভাষা পরিবর্তন করুন':'Change language',
    'তথ্য এই ডিভাইসের ব্রাউজারেই থাকবে; অ্যাকাউন্টে সিঙ্ক হবে না।':'Data stays in this browser on this device and is not synced to an account.',
    "ভালো CV তৈরির সহজ নির্দেশনা":"Simple tips for creating a good CV",
    "CV-তে পূর্ণ নাম, সচল ফোন নম্বর ও ইমেইল, শিক্ষাগত যোগ্যতা, কাজের অভিজ্ঞতা এবং প্রাসঙ্গিক দক্ষতা পরিষ্কারভাবে লিখুন। যে পদের জন্য আবেদন করবেন, সেই পদের সঙ্গে সম্পর্কিত অভিজ্ঞতা ও দক্ষতা আগে উল্লেখ করুন।":"Clearly include your full name, active phone number and email, education, work experience and relevant skills. Put experience and skills related to the job you are applying for first.",
    "CV তৈরির সময় যা খেয়াল রাখবেন":"What to keep in mind when creating a CV",
    "তথ্য সত্য ও হালনাগাদ রাখুন; অপ্রয়োজনীয় ব্যক্তিগত তথ্য দেবেন না।":"Keep information accurate and up to date; do not include unnecessary personal details.",
    "কাজের অভিজ্ঞতায় দায়িত্ব ও অর্জন সংক্ষেপে লিখুন।":"Briefly describe your responsibilities and achievements in your work experience.",
    "বানান ও যোগাযোগের তথ্য যাচাই করে নিন।":"Check spelling and contact details.",
    "PDF সংরক্ষণের আগে প্রিভিউ দেখে নিন।":"Review the preview before saving the PDF.",
    "CV কি সার্ভারে সংরক্ষিত হয়?":"Is the CV stored on a server?",
    "এই CV Builder-এ দেওয়া তথ্য আপনার ব্রাউজারেই ব্যবহার করে প্রিভিউ তৈরি হয়; CV কোনো সার্ভারে পাঠানো হয় না। PDF সংরক্ষণ করতে প্রিন্ট অপশন ব্যবহার করুন।":"The information entered in this CV Builder is used in your browser to create a preview; the CV is not sent to a server. Use the print option to save a PDF.",
    "স্কিল টেস্ট":"Skill test",
    "চাকরির পরীক্ষার প্রস্তুতিতে স্কিল টেস্ট":"Skill tests for job exam preparation",
    "বাংলা, ইংরেজি, গণিত ও সাধারণ জ্ঞানের ছোট প্রশ্নের মাধ্যমে নিয়মিত অনুশীলন করুন। বিষয় নির্বাচন করে ৫ বা ১০টি প্রশ্নের পরীক্ষা দিতে পারবেন। শেষে সঠিক উত্তরের ভিত্তিতে আপনার স্কোর দেখানো হবে।":"Practise regularly with short questions in Bangla, English, maths and general knowledge. Choose a subject and take a test with 5 or 10 questions. Your score is shown based on correct answers.",
    "কীভাবে অনুশীলন করবেন":"How to practise",
    "প্রথমে একটি বিষয় বেছে নিন, অথবা সব বিষয় থেকে প্রশ্ন নিন।":"Choose one subject first, or take questions from all subjects.",
    "সময় নিয়ে প্রতিটি প্রশ্নের উত্তর দিন এবং ফলাফল দেখুন।":"Answer each question carefully and review your result.",
    "ভুল হওয়া বিষয়গুলো নোট করে আবার অনুশীলন করুন।":"Note the topics you got wrong and practise them again.",
    "নিয়োগ পরীক্ষার প্রস্তুতির জন্য মূল পাঠ্যবই ও অফিসিয়াল সিলেবাসও অনুসরণ করুন।":"Also follow textbooks and the official syllabus when preparing for recruitment exams.",
    "দ্রষ্টব্য:":"Note:",
    "এটি সাধারণ অনুশীলনী; কোনো সরকারি নিয়োগ পরীক্ষা, স্বীকৃত সার্টিফিকেশন বা চাকরির নিশ্চয়তা নয়।":"This is general practice only; it is not an official recruitment exam, recognised certification or a guarantee of employment.",
    "বাংলাদেশের চাকরির পরীক্ষার প্রস্তুতির পরিকল্পনা":"Bangladesh job exam preparation plan",
    "সরকারি ও বেসরকারি চাকরির লিখিত পরীক্ষায় ভালো করতে নিয়মিত অনুশীলন, মৌলিক ধারণা পরিষ্কার রাখা এবং সময় ব্যবস্থাপনা গুরুত্বপূর্ণ। নিজের শিক্ষাগত যোগ্যতা ও লক্ষ্য করা পদের পরীক্ষার ধরন অনুযায়ী প্রস্তুতির পরিকল্পনা করুন।":"Regular practice, clear fundamentals and time management are important for written exams for government and private jobs. Plan your preparation according to your education and the exam format for your target position.",
    "ব্যাকরণ, শুদ্ধ বানান, সমার্থক ও বিপরীত শব্দ, বাগধারা, এক কথায় প্রকাশ এবং অনুচ্ছেদ বোঝার অনুশীলন করুন। প্রতিদিন নতুন শব্দ শিখে বাক্যে ব্যবহার করলে মনে রাখা সহজ হয়।":"Practise grammar, correct spelling, synonyms and antonyms, idioms, one-word substitutions and reading comprehension. Learning new words daily and using them in sentences makes them easier to remember.",
    "Parts of speech, tense, subject-verb agreement, article, preposition, vocabulary, synonym-antonym এবং reading comprehension অনুশীলন করুন। শুধু উত্তর মুখস্থ না করে নিয়মটি কেন সঠিক তা বুঝুন।":"Practise parts of speech, tense, subject-verb agreement, articles, prepositions, vocabulary, synonyms, antonyms and reading comprehension. Understand why a rule is correct instead of memorising answers.",
    "শতকরা, অনুপাত, লাভ-ক্ষতি, গড়, সুদ, সময় ও কাজ, সময়-দূরত্ব এবং সাধারণ পাটিগণিতের সমস্যা ধাপে ধাপে সমাধান করুন। দ্রুত উত্তর দেওয়ার আগে হিসাবের নির্ভুলতা নিশ্চিত করুন।":"Solve problems on percentages, ratios, profit and loss, averages, interest, time and work, speed and distance, and basic arithmetic step by step. Check accuracy before trying to answer quickly.",
    "বাংলাদেশ বিষয়াবলি, মুক্তিযুদ্ধ, সংবিধানের মৌলিক বিষয়, ভূগোল, অর্থনীতি, বিজ্ঞান ও সাম্প্রতিক গুরুত্বপূর্ণ ঘটনা পড়ুন। সাম্প্রতিক তথ্যের জন্য নির্ভরযোগ্য ও হালনাগাদ উৎস ব্যবহার করুন।":"Study Bangladesh affairs, the Liberation War, basic constitutional topics, geography, economics, science and important current events. Use reliable, up-to-date sources for current information.",
    "৭ দিনের সহজ অনুশীলন রুটিন":"A simple 7-day practice routine",
    "১ম দিন: বাংলা ব্যাকরণ ও শব্দভাণ্ডার।":"Day 1: Bangla grammar and vocabulary.",
    "২য় দিন: ইংরেজি grammar ও vocabulary।":"Day 2: English grammar and vocabulary.",
    "৩য় দিন: শতকরা, অনুপাত ও গড়।":"Day 3: Percentages, ratios and averages.",
    "৪র্থ দিন: বাংলাদেশ বিষয়াবলি ও সাধারণ জ্ঞান।":"Day 4: Bangladesh affairs and general knowledge.",
    "৫ম দিন: দুর্বল বিষয়গুলোর পুনরাবৃত্তি।":"Day 5: Review weaker topics.",
    "৬ষ্ঠ দিন: সময় ধরে মডেল টেস্ট।":"Day 6: Take a timed mock test.",
    "৭ম দিন: ভুল বিশ্লেষণ ও পরবর্তী সপ্তাহের পরিকল্পনা।":"Day 7: Review mistakes and plan the next week.",
    "এই ওয়েবসাইটের স্কিল টেস্টটি ছোট অনুশীলনের জন্য। প্রশ্নের সংখ্যা সীমিত; তাই পূর্ণাঙ্গ নিয়োগ পরীক্ষার সিলেবাস, বিগত বছরের প্রশ্ন এবং মূল বিজ্ঞপ্তিতে দেওয়া নির্দেশনাও অনুসরণ করুন।":"The skill test on this website is for short practice sessions and has a limited number of questions. Also follow the full recruitment exam syllabus, previous years’ questions and instructions in the original notice.",
  };
  const sorted=Object.keys(dictionary).sort((a,b)=>b.length-a.length);
  const textOriginal=new WeakMap(),attrOriginal=new WeakMap();
  const digits={'০':'0','১':'1','২':'2','৩':'3','৪':'4','৫':'5','৬':'6','৭':'7','৮':'8','৯':'9'};
  function translate(value,lang){
    let out=String(value??'');
    if(lang==='bn')return out;
    const trimmed=out.trim();
    if(dictionary[trimmed])return out.replace(trimmed,dictionary[trimmed]);
    for(const key of sorted){if(key==='বাংলা')continue;if(key.length>3&&out.includes(key))out=out.split(key).join(dictionary[key]);}
    return out.replace(/[০-৯]/g,ch=>digits[ch]||ch);
  }
  function scan(root){
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
    while(walker.nextNode()){
      const node=walker.currentNode;
      if(!textOriginal.has(node))textOriginal.set(node,node.nodeValue);
      node.nodeValue=translate(textOriginal.get(node),document.documentElement.lang||'bn');
    }
    if(root.querySelectorAll)root.querySelectorAll('input,textarea,select,option,button,[aria-label],[title]').forEach(el=>{
      if(!attrOriginal.has(el))attrOriginal.set(el,{});
      const saved=attrOriginal.get(el);
      ['placeholder','aria-label','title'].forEach(name=>{
        if(el.hasAttribute(name)){
          if(!(name in saved))saved[name]=el.getAttribute(name);
          el.setAttribute(name,translate(saved[name],document.documentElement.lang||'bn'));
        }
      });
    });
  }
  const button=document.getElementById('langToggle');
  function setLang(lang){
    document.documentElement.lang=lang;
    try{localStorage.setItem(KEY,lang)}catch{}
    scan(document.body);
    if(button){button.textContent=lang==='bn'?'English':'বাংলা';button.setAttribute('aria-label',lang==='bn'?'ভাষা পরিবর্তন করুন':'Change language');}
    const title=document.querySelector('title');
    if(title){
      const bnTitle=document.body.dataset.titleBn||'চাকরির খবর';
      const enTitle=document.body.dataset.titleEn||'Chakrir Khobor';
      title.textContent=lang==='bn'?bnTitle:enTitle;
    }
  }
  let initial='bn';try{initial=localStorage.getItem(KEY)==='en'?'en':'bn'}catch{}
  setLang(initial);
  button?.addEventListener('click',()=>setLang(document.documentElement.lang==='bn'?'en':'bn'));
  new MutationObserver(records=>records.forEach(record=>record.addedNodes.forEach(node=>{
    if(node.nodeType===Node.TEXT_NODE){if(!textOriginal.has(node))textOriginal.set(node,node.nodeValue);node.nodeValue=translate(textOriginal.get(node),document.documentElement.lang||'bn');}
    else if(node.nodeType===Node.ELEMENT_NODE)scan(node);
  }))).observe(document.body,{childList:true,subtree:true});
})();