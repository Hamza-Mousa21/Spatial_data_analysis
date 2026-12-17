// Verified knowledge base on solid-waste landfill and burning-site conditions
// in Palestine and Nablus, with a small BM25 retriever (RAG) for the chatbot.
//
// Every condition keeps its source. National Palestinian law sets the permit
// and EIA rules; the numeric buffers come from a published West Bank GIS model
// (Helal 2022), a 2010 Palestinian GIS paper, and World Bank/EQA guidance.
// They are not presented as a binding national numeric standard.
export const SOURCES = {
  law7: {
    title: 'قانون حماية البيئة رقم 7 لسنة 1999',
    short: 'قانون البيئة 7/1999',
    org: 'سلطة جودة البيئة الفلسطينية',
    year: 1999,
    type: 'تشريع فلسطيني',
    url: 'https://environment.ps/wp-content/uploads/mediafiles/Law_No_7_For_The_Year_1999_Concerning_The_Environment.pdf',
  },
  eia2000: {
    title: 'سياسة تقييم الأثر البيئي الفلسطينية',
    short: 'سياسة تقييم الأثر البيئي 2000',
    org: 'سلطة جودة البيئة الفلسطينية',
    year: 2000,
    type: 'سياسة فلسطينية',
    url: 'https://environment.ps/wp-content/uploads/2022/06/Environment_Impact_Assessment_Policy_en.pdf',
  },
  eqa2004: {
    title: 'أنظمة إدارة النفايات الصلبة 2004 كما وردت في تقييم البنك الدولي 2012',
    short: 'أنظمة النفايات الصلبة 2004',
    org: 'سلطة جودة البيئة الفلسطينية / البنك الدولي',
    year: 2004,
    type: 'أنظمة فلسطينية',
    url: 'https://documents1.worldbank.org/curated/en/365191468329968693/pdf/E29440V10SF0MN000PUBLIC00Box379794B.pdf',
  },
  wb2012: {
    title: 'تقييم الأثر البيئي والاجتماعي لمشروع إدارة النفايات الصلبة',
    short: 'تقييم البنك الدولي 2012',
    org: 'البنك الدولي',
    year: 2012,
    type: 'تقرير دولي',
    url: 'https://www.jsc-krm.ps/Data/Images/c715e444-151f-4e95-a6c4-26a7ddffc640.pdf',
  },
  helal2022: {
    title: 'إطار تقييم متعدد المعايير مع GIS لاختيار مواقع المكبات في الضفة الغربية',
    short: 'هلال 2022',
    org: 'Helal, Advances in Civil Engineering',
    year: 2022,
    type: 'بحث محكم',
    url: 'https://onlinelibrary.wiley.com/doi/10.1155/2022/9367256',
  },
  paper2010: {
    title: 'اختيار موقع مكب النفايات متعدد المعايير باستخدام GIS: حالة من فلسطين',
    short: 'ورقة 2010 الفلسطينية',
    org: 'The Open Environmental Engineering Journal',
    year: 2010,
    type: 'بحث محكم',
    url: 'https://benthamopenarchives.com/contents/pdf/TOENVIEJ/TOENVIEJ-3-33.pdf',
  },
  zaf2017: {
    title: 'تقييم الآثار الجغرافية المكانية لمكب زهرة الفنجان شمال الضفة الغربية',
    short: 'دراسة زهرة الفنجان 2017',
    org: 'El-Kelani et al., IUG Journal of Natural Studies',
    year: 2017,
    type: 'بحث محكم',
    url: 'https://journals.iugaza.edu.ps/index.php/IUGNS/article/download/2570/1775/8703',
  },
  arij2010: {
    title: 'تحديات إدارة النفايات الصلبة في مدينة نابلس',
    short: 'دراسة أريج لنابلس 2010',
    org: 'أريج (ARIJ)',
    year: 2010,
    type: 'دراسة حالة نابلس',
    url: 'https://www.arij.org/wp-content/uploads/2014/01/Final_Nablus_Case_Study_English.pdf',
  },
  sesa2021: {
    title: 'التقييم الاستراتيجي البيئي والاجتماعي لخمس مناطق حضرية في الضفة الغربية وقطاع غزة',
    short: 'تقييم SESA 2021',
    org: 'وزارة الحكم المحلي وصندوق تطوير وإقراض الهيئات المحلية',
    year: 2021,
    type: 'تقرير رسمي',
    url: 'https://mdlf.org.ps/ar/File/2eea17y3074583Y2eea17/Strategic-Environmental-and-Social-Assessment-(SESA)-Report-for-Five-Targeted-Urban-Areas-in-the-West-Bank-and-Gaza-(June-2021)',
  },
  wafa: {
    title: 'النفايات الصلبة في الأراضي الفلسطينية: معايير تصميم المكبات',
    short: 'معايير تصميم المكبات - وفا',
    org: 'وكالة الأنباء والمعلومات الفلسطينية (وفا)',
    year: 2002,
    type: 'مصدر فلسطيني منشور',
    url: 'https://info.wafa.ps/Pages/Details/30046',
  },
  jica2019: {
    title: 'دليل مقترح للتدقيق البيئي لمكبات النفايات الصلبة في فلسطين',
    short: 'دليل JICA 2019',
    org: 'JICA',
    year: 2019,
    type: 'دليل فني',
    url: 'https://openjicareport.jica.go.jp/pdf/1000041684_02.pdf',
  },
};

// Chunks for retrieval. Text is Arabic; keywords help both Arabic and English questions.
export const CHUNKS = [
  {
    id: 'law-disposal-burning',
    title: 'القانون الفلسطيني: الطمر والحرق في مواقع مرخصة فقط',
    category: 'law',
    keywords: ['قانون', 'ترخيص', 'حرق', 'حرق مكشوف', 'ترميد', 'incineration', 'burning', 'law', 'article 23', 'سلطة جودة البيئة', 'EQA'],
    sourceIds: ['law7'],
    text: 'قانون حماية البيئة رقم 7 لسنة 1999 يمنع إلقاء النفايات الصلبة أو معالجتها أو حرقها (الترميد) إلا في الأماكن المخصصة لذلك وبالشروط التي تحددها سلطة جودة البيئة لحماية البيئة (المادة 23). المادة 7 تجعل سلطة جودة البيئة مسؤولة عن الخطة الوطنية لإدارة النفايات الصلبة وتحديد طرق التخلص منها ومواقعها، والمادة 9 تخولها تحديد مواصفات مواقع مكبات النفايات. لذلك منطقة النفايات الكلية الجديدة هي موقع طمر صحي وحرق خاضع للرقابة في موقع مرخص، وليس حرقًا مكشوفًا أو عشوائيًا.',
  },
  {
    id: 'law-eia',
    title: 'تقييم الأثر البيئي والموافقة البيئية قبل الترخيص',
    category: 'law',
    keywords: ['تقييم الأثر البيئي', 'EIA', 'موافقة بيئية', 'ترخيص', 'سياسة', 'environmental approval'],
    sourceIds: ['law7', 'eia2000', 'wb2012'],
    text: 'قانون البيئة 7/1999 (المواد 45-48) يلزم المشاريع المحددة بالحصول على موافقة بيئية من سلطة جودة البيئة قبل الترخيص، وبإعداد تقييم أثر بيئي (EIA). سياسة تقييم الأثر البيئي الفلسطينية لعام 2000 تضع مواقع التخلص من النفايات الصلبة ضمن المشاريع التي تتطلب تقييم أثر بيئي. تقييم البنك الدولي 2012 يذكر أن الموافقة البيئية مطلوبة لمكبات النفايات وأن الأنظمة الفلسطينية 2004 تطلب تقييمًا بيئيًا وموافقة قبل التشغيل.',
  },
  {
    id: 'burning-conditions',
    title: 'شروط حرق النفايات: حرق خاضع للرقابة لا حرق مكشوف',
    category: 'burning',
    keywords: ['حرق', 'حرق مكشوف', 'ترميد', 'دخان', 'هواء', 'صحة', 'incineration', 'burning', 'smoke', 'air'],
    sourceIds: ['law7', 'arij2010', 'wafa', 'jica2019'],
    text: 'المادة 23 من قانون البيئة 7/1999 تحظر حرق النفايات إلا في المواقع المخصصة وبشروط سلطة جودة البيئة. مراجعة معايير النفايات المنشورة على موقع سلطة جودة البيئة تذكر أن الحرق الآلي مسموح وفق ضوابط بينما الحرق العشوائي ممنوع. دراسة أريج لنابلس 2010 تذكر أن حرق النفايات في الحاويات أو في العراء ممارسة خاطئة تسبب أمراض الجهاز التنفسي والسرطان وتلوث الهواء. الترميد الصناعي يقلل حجم النفايات إلى 8-15% لكنه مكلف وينتج ملوثات هوائية. لذلك يجب تصميم أي حرق داخل الموقع الكلي ضمن منشأة مرخصة بموافقة EQA وبعد تقييم أثر بيئي، مع منع الحرق المكشوف.',
  },
  {
    id: 'residential-buffer',
    title: 'المسافة عن المناطق السكنية: 1500 م في نموذج الضفة الغربية',
    category: 'social',
    keywords: ['سكان', 'سكنية', 'منازل', 'تجمعات', 'رائحة', 'مسافة', 'حرمة', 'residential', 'houses', 'buffer', '1500', 'odour'],
    sourceIds: ['helal2022', 'wb2012', 'eqa2004'],
    text: 'نموذج هلال 2022 لاختيار مواقع المكبات في الضفة الغربية يستبعد المناطق السكنية الفلسطينية ضمن مسافة 1500 متر ويشترط أن يكون الموقع أبعد من 1500 متر عن المناطق العمرانية؛ والسبب حماية الناس من الروائح والآثار الصحية. تقييم البنك الدولي 2012 وأنظمة سلطة جودة البيئة 2004 تذكران أن المكب يجب أن يكون على "مسافة كبيرة" من المناطق السكنية والتجارية لكنهما لا يحددان رقمًا وطنيًا ملزمًا. دراسة حالة مشروع غزة في تقييم 2012 استبعدت أقل من 200-300 متر، وهذا رقم خاص بالمشروع وليس قانونًا وطنيًا. عند اختيار المناطق الجديدة نعتمد حد 1500 متر من الأبنية والتجمعات السكنية.',
  },
  {
    id: 'water-buffers',
    title: 'المياه: 100 م عن الأودية والمجاري و360 م عن الآبار والينابيع',
    category: 'water',
    keywords: ['مياه', 'بئر', 'آبار', 'ينبوع', 'ينابيع', 'وادي', 'أودية', 'مجرى', 'صرف', 'مياه جوفية', 'water', 'well', 'spring', 'stream', 'wadi', 'groundwater'],
    sourceIds: ['helal2022', 'paper2010', 'zaf2017', 'wb2012'],
    text: 'نموذج هلال 2022 يمنع وضع المكب داخل 100 متر من الأودية والمجاري المائية، وداخل 360 متر من الآبار وداخل 360 متر من الينابيع. الورقة الفلسطينية 2010 تستخدم حرمة أوسع: 2 كم عن الآبار و1.5 كم عن الينابيع و1 كم عن المحميات الطبيعية. تقييم البنك الدولي 2012 يطلب تجنب طبقات المياه الجوفية المهمة عالية الهشاشة والتكوينات الجيولوجية والصدوع، وحماية المياه السطحية والجوفية. دراسة زهرة الفنجان 2017 وجدت أن الموقع فوق الخزان الجوفي الفرعي لجنين/الإيوسين وأن آبار المياه الجوفية الضحلة هناك غالبًا أقل من 25 مترًا، وأن العصارة ومياه الأمطار تصل إلى مجاري قريبة. لذلك نطبق حد 100 م عن الأودية والمجاري و360 م عن الآبار والينابيع، ونفضل الابتعاد أكثر.',
  },
  {
    id: 'roads-access',
    title: 'الطرق: أكثر من 500 م عن الطريق الرئيسي و1-2 كم أفضل مسافة',
    category: 'roads',
    keywords: ['طريق', 'طرق', 'وصول', 'نقل', 'شاحنة', 'road', 'access', 'truck', 'distance'],
    sourceIds: ['helal2022', 'paper2010', 'wafa'],
    text: 'نموذج هلال 2022 يشترط أن يكون الموقع بعيدًا أكثر من 500 متر عن الطريق الرئيسي القريب، وأن تكون المسافة المفضلة بين 1 و2 كم، وأن المسافة الأكبر من 3 كم بعيدة جدًا. الورقة الفلسطينية 2010 تستخدم حرمة 1 كم عن الطرق. تقرير البنك الدولي 2012 ومعايير وفا لتجهيز المكبات تطلبان طريق وصول سهلة وصالحة في كل الأحوال الجوية مع أرضية صلبة. يعني ذلك أن الموقع يجب أن يوصل بطريق، لكن ليس ملاصقًا للطريق الرئيسي أو قريبًا من الناس والمرور.',
  },
  {
    id: 'slope-topography',
    title: 'الميل: 0-5% الأفضل والأكبر من 35% غير مناسب',
    category: 'terrain',
    keywords: ['ميل', 'انحدار', 'طبوغرافيا', 'منحدر', 'تربة', 'ارتفاع', 'slope', 'terrain', 'elevation', 'gradient'],
    sourceIds: ['helal2022', 'paper2010', 'zaf2017'],
    text: 'نموذج هلال 2022 يعطي الميل 0-5% أعلى درجة، ثم 5-10%، ثم 10-15%، وينخفض كثيرًا عند 25-35% ويعطي صفرًا للميل الأكبر من 35%. الورقة الفلسطينية 2010 تشترط ميلًا أقل من 5%. دراسة زهرة الفنجان 2017 تذكر أن الأرض المسطحة ذات الميل الخفيف مناسبة، وأن الميل الشديد يسبب التعرض للتعرية وصعوبة التسوية وانزلاق النفايات نحو الأودية. لذلك نطبق شرط الميل <= 15% ونفضل <= 5%، ونقيس الميل من نموذج الارتفاع الرقمي الخارجي.',
  },
  {
    id: 'land-use-biodiversity',
    title: 'استخدام الأرض: لا سكن ولا غابات ولا محميات ولا زراعة عالية القيمة',
    category: 'land',
    keywords: ['أرض', 'أراضي', 'استخدام', 'زراعة', 'غابات', 'محميات', 'تنوع', 'محمية', 'أرض دولة', 'land', 'forest', 'agriculture', 'reserve', 'biodiversity', 'state land'],
    sourceIds: ['helal2022', 'paper2010', 'wb2012'],
    text: 'نموذج هلال 2022 يستبعد الغابات نهائيًا، ويستبعد المناطق الطبيعية والمحميات والتنوع الحيوي والمناظر الطبيعية مع حرمة 100 متر، ويستبعد المناطق السكنية. الأراضي الزراعية عالية القيمة يجب تجنبها، والمتوسطة مقبولة، والمنخفضة القيمة هي الأفضل؛ وأرض الدولة أفضل من الأرض الخاصة. الورقة الفلسطينية 2010 تستبعد الغابات وتستخدم حرمة 1 كم للمحميات الطبيعية وتفضل التربة الطينية. تقييم البنك الدولي 2012 يطلب اعتبار استخدام الأرض والمساحة وتوفر مواد الغطاء اليومي والبيئة والتراث الأثري. نموذج هلال يستبعد أيضًا مناطق (أ) لأنها مكتظة بالسكان، ويعطي المناطق (ب) و(ج) درجات أعلى.',
  },
  {
    id: 'archaeology-heritage',
    title: 'الآثار: حرمة 300 متر',
    category: 'heritage',
    keywords: ['آثار', 'أثرية', 'تراث', 'حرمة', 'archaeology', 'heritage', '300'],
    sourceIds: ['helal2022', 'paper2010', 'wb2012'],
    text: 'نموذج هلال 2022 وعدة مراجع فلسطينية يشترطون حرمة 300 متر حول المواقع الأثرية، ولا يوضع المكب داخل هذه المسافة. تقييم البنك الدولي 2012 يدرج المواقع الأثرية والتراث الثقافي ضمن اعتبارات اختيار الموقع. نطبق شرط البعد 300 متر على الأقل عن المواقع الأثرية المسجلة، ويجب التحقق من موقع المكب مع وزارة السياحة والآثار قبل الاعتماد.',
  },
  {
    id: 'geology-soil-groundwater',
    title: 'الجيولوجيا والتربة والمياه الجوفية: تربة منخفضة النفاذية وحماية الخزان الجوفي',
    category: 'geology',
    keywords: ['جيولوجيا', 'تربة', 'طين', 'نفاذية', 'خزان', 'جوفي', 'صدوع', 'geology', 'soil', 'clay', 'permeability', 'aquifer', 'groundwater'],
    sourceIds: ['wb2012', 'helal2022', 'paper2010', 'zaf2017'],
    text: 'تقييم البنك الدولي 2012 (القسم 3.8.1) يطلب ألا يوضع المكب على خزان جوفي إقليمي مهم عالي الهشاشة للتلوث، ولا على صدوع جيولوجية، مع اعتبار التربة والتضاريس والهيدرولوجيا. نموذج هلال 2022 يشترط تجنب التربة الحساسة أو النفاذة التي تسمح بتسرب العصارة، ويعطي هشاشة التربة والتلوث وزنًا عاليًا. الورقة الفلسطينية 2010 تفضل التربة الطينية. دراسة زهرة الفنجان 2017 في نابلس تصف تربة طينية وطين مارلي فوق الخزان الجوفي الفرعي لجنين/الإيوسين، وآبارًا ضحلة أقل من 25 مترًا. لذلك يجب في التصميم النهائي عمل دراسات جيوتقنية وهيدروجيولوجية، وبطانة وعزل وخلايا منفصلة للنفايات الخطرة، ومراقبة المياه الجوفية والعصارة.',
  },
  {
    id: 'landfill-engineering',
    title: 'مواصفات المكب الصحي: بطانة وعصارة وغطاء يومي ومراقبة 20 سنة',
    category: 'engineering',
    keywords: ['مكب', 'طمر', 'بطانة', 'عصارة', 'سياج', 'بوابة', 'ميزان', 'غاز', 'إغلاق', 'landfill', 'liner', 'leachate', 'gas', 'fence', 'monitoring', 'cover'],
    sourceIds: ['eqa2004', 'wb2012', 'wafa', 'law7'],
    text: 'أنظمة سلطة جودة البيئة 2004 (كما نقلها تقييم البنك الدولي 2012) تشترط موافقة بيئية، وفصل خلايا النفايات الخاملة وغير الخطرة والخطرة، وعدم خلط الخطرة بغير الخطرة، وبطانة وطبقة حماية، وجمع العصارة، ومراقبة المياه الجوفية، وغطاء ترابي يومي، وسياج، وسجل للنفايات، ومسؤولية مراقبة بعد الإغلاق لمدة 20 سنة على الأقل تشمل الغاز والعصارة. معايير التصميم الفلسطينية المنشورة (وفا) تنصح بعمر تشغيلي 20 سنة على الأقل (حد أدنى مطلق 10 سنوات)، بطانة ترابية طبيعية سماكتها 0.5 م على الأقل أو غشاء HDPE، طبقة صرف للسوائل سماكتها 0.3 م على الأقل فوق البطانة، بوابة وحراسة وسياج محيطي وجسر توزين وطريق وصول ومعدات ومختبر ونظام جمع غاز. دراسة زهرة الفنجان 2017 تذكر أن الموقع يعاني من التحميل الزائد وتلوث المجاري القريبة بالعصارة ومياه الأمطار.',
  },
  {
    id: 'nablus-context',
    title: 'واقع النفايات في نابلس: محطة الصيرفي ومكب زهرة الفنجان',
    category: 'nablus',
    keywords: ['نابلس', 'الصيرفي', 'السرافي', 'زهرة الفنجان', 'مكب', 'محطة تحويل', 'نفايات', 'حرق', 'Nablus', 'Sairafi', 'Sayrafi', 'Zahrat', 'Finjan'],
    sourceIds: ['arij2010', 'sesa2021', 'zaf2017'],
    text: 'دراسة أريج لنابلس 2010 تذكر أن نابلس تنتج نحو 200 طن نفايات يوميًا، وأن محطة التحويل الوحيدة في المدينة هي محطة الصيرفي في المنطقة (أ)، ومنها تنقل النفايات إلى مكب زهرة الفنجان في محافظة جنين للطمر النهائي. التقرير نفسه يذكر أن الحرق العشوائي في الحاويات أو في العراء ممارسة شائعة وخطرة على الصحة. التقييم الاستراتيجي 2021 يذكر أن 88% من نفايات محافظة نابلس تنقل نحو 40 كم إلى مكب زهرة الفنجان الذي أوشك على الامتلاء، وأن 8% من النفايات تذهب إلى مكبات عشوائية (منها 8 مكبات عشوائية في منطقة نابلس الحضرية) و4% يعاد تدويرها. دراسة زهرة الفنجان 2017 تقع نحو 23 كم شمال نابلس وعلى بعد 2 كم من طريق نابلس-جنين. لذلك الحاجة قائمة لموقعين جديدين داخل محافظة نابلس لطمر النفايات وحرقها بشكل خاضع للرقابة.',
  },
  {
    id: 'airports-wind',
    title: 'المطارات والرياح والرؤية: دراسات داخل تقييم الأثر البيئي',
    category: 'air',
    keywords: ['مطار', 'طيران', 'طيور', 'رياح', 'رؤية', 'airport', 'wind', 'visibility', 'birds', 'ICAO'],
    sourceIds: ['wb2012', 'helal2022'],
    text: 'تقييم البنك الدولي 2012 (القسم 3.8.1) يطلب تقييم خطر اصطدام الطيور بالطائرات حسب توصيات منظمة الطيران المدني الدولية (ICAO) وتجنب مسارات الطيران القريبة، وتحديد اتجاه الرياح وقوتها، واعتبار رؤية الموقع. نموذج هلال 2022 يدرج الرياح والأمطار ودرجة الحرارة كمحددات مناخية بوزن 4% لكل منها. هذه العوامل لا تغني عن دراسة الأثر البيئي والطيران المدني قبل الترخيص.',
  },
  {
    id: 'politics-land',
    title: 'التصنيف السياسي وملكية الأرض: تفضيل أرض الدولة وتجنب المناطق المكتظة',
    category: 'land',
    keywords: ['منطقة أ', 'منطقة ب', 'منطقة ج', 'أرض دولة', 'ملكية', 'مستوطنات', 'جدار', 'Area A', 'Area B', 'Area C', 'state land', 'ownership', 'settlement'],
    sourceIds: ['helal2022', 'sesa2021'],
    text: 'نموذج هلال 2022 يستبعد مناطق (أ) من اختيار المكبات لأنها مكتظة بالسكان، ويعطي مناطق (ب) و(ج) درجات أعلى، ويفضل أرض الدولة على الأرض الخاصة، ويستبعد المناطق المغلقة بالجدار ويعطي حرمة 500 متر للمستوطنات الإسرائيلية. تقييم SESA 2021 يذكر أن من أسباب انتشار المكبات العشوائية بعد المسافة عن مكب زهرة الفنجان. لا تتوفر في مشروعنا طبقة ملكية الأرض أو تصنيف (أ/ب/ج) محدثة، لذلك يجب التحقق منها مع وزارة الحكم المحلي والمجلس المشترك قبل اعتماد أي موقع نهائي.',
  },
  {
    id: 'selection-summary',
    title: 'ملخص شروط اختيار الموقع التي نستخدمها',
    category: 'selection',
    keywords: ['اختيار', 'معايير', 'شروط', 'منطقة', 'مناطق', 'لماذا', 'سبب', 'why', 'criteria', 'conditions', 'selection'],
    sourceIds: ['helal2022', 'paper2010', 'wb2012', 'law7', 'eqa2004', 'arij2010', 'zaf2017'],
    text: 'شروط اختيار منطقة النفايات الكلية (طمر وحرق خاضع للرقابة) داخل محافظة نابلس: (1) داخل حدود محافظة نابلس؛ (2) أبعد من 1500 متر عن الأبنية والتجمعات السكنية؛ (3) أبعد من 100 متر عن الأودية والمجاري المائية؛ (4) أبعد من 360 متر عن الآبار والينابيع؛ (5) أبعد من 300 متر عن المواقع الأثرية؛ (6) أبعد من 100 متر عن المحميات والغابات والمناطق الحساسة، وليست داخل غابة أو محمية؛ (7) المسافة عن الطريق الرئيسي أكثر من 500 متر ويفضل 1-2 كم ولا تتجاوز 3 كم؛ (8) الميل <= 15% ويفضل <= 5%؛ (9) أرض غير زراعية عالية القيمة وغير سكنية، ويفضل أرض دولة أو أرض جرداء؛ (10) المساحة كافية (الورقة الفلسطينية 2010 تشترط أكثر من 10,000 م²). هذه الشروط مأخوذة من القانون الفلسطيني وسياسة تقييم الأثر البيئي ومصادر منشورة في فلسطين والضفة الغربية، والأرقام العددية من نموذج هلال 2022 والورقة الفلسطينية 2010 وليست قانونًا وطنيًا موحدًا؛ الاعتماد النهائي يحتاج تقييم أثر بيئي وموافقة سلطة جودة البيئة.',
  },
];

// ---------- Retrieval (BM25) ----------
const AR_DIACRITICS = /[\u064B-\u065F\u0670\u0640]/g;
const STOPWORDS = new Set([
  'من', 'في', 'على', 'عن', 'الي', 'الى', 'ما', 'ماذا', 'هل', 'لماذا', 'كيف', 'متي', 'هذا', 'هذه', 'هذان', 'ذلك', 'تلك',
  'التي', 'الذي', 'الذين', 'و', 'او', 'أو', 'ان', 'أن', 'إن', 'مع', 'هو', 'هي', 'هم', 'كان', 'كانت', 'يكون', 'تكون',
  'لا', 'لم', 'لن', 'كل', 'بعض', 'اي', 'أي', 'ثم', 'حيث', 'قد', 'بعد', 'قبل', 'عند', 'لدي', 'لدى', 'بين', 'حول', 'ضد',
  'the', 'of', 'and', 'to', 'in', 'a', 'an', 'is', 'are', 'was', 'were', 'for', 'on', 'at', 'by', 'with', 'from', 'why',
  'how', 'what', 'which', 'that', 'this', 'these', 'those', 'it', 'be', 'or', 'as', 'do', 'does', 'did',
]);
const EXPANSIONS = {
  'اختيار': ['معايير', 'شروط', 'منطقة', 'موقع', 'سبب'],
  'اخترت': ['معايير', 'شروط', 'منطقة', 'موقع', 'سبب'],
  'اختير': ['معايير', 'شروط', 'منطقة', 'موقع', 'سبب'],
  'اختيرت': ['معايير', 'شروط', 'منطقة', 'موقع', 'سبب'],
  'سبب': ['اختيار', 'معايير', 'شروط'],
  'منطقة': ['مناطق', 'موقع', 'مكب', 'شروط'],
  'مناطق': ['منطقة', 'موقع', 'مكب', 'شروط'],
  'مكب': ['مكبات', 'طمر', 'ردم', 'نفايات'],
  'حرق': ['ترميد', 'حرق', 'اشتعال'],
  'ترميد': ['حرق', 'ترميد'],
  'شروط': ['معايير', 'اختيار', 'اشتراطات'],
  'معايير': ['شروط', 'اختيار'],
  'مياه': ['بئر', 'ينبوع', 'وادي', 'مياه', 'جوفية'],
  'نابلس': ['نابلس', 'الصيرفي', 'الفنجان', 'محافظة'],
  'سكان': ['سكنية', 'منازل', 'تجمعات', 'سكان'],
  'طريق': ['طرق', 'وصول'],
  'ميل': ['انحدار', 'طبوغرافيا'],
  'تربة': ['جيولوجيا', 'طين', 'نفاذية'],
  'ابار': ['بئر', 'ينبوع', 'مياه', 'جوفية', 'وادي'],
  'بئر': ['ابار', 'ينبوع', 'مياه', 'جوفية'],
  'ينابيع': ['ينبوع', 'بئر', 'مياه'],
  'منازل': ['سكنية', 'سكان', 'تجمعات'],
  'نفايات': ['مكب', 'طمر', 'حرق', 'نفايه'],
};
const AR_STOP_FOR_QUERY = new Set([...STOPWORDS, 'اخترت', 'اختيرت', 'هذه', 'هذا', 'المنطقة', 'المناطق', 'يرجى', 'فضلًا', 'فضلا', 'اشرح', 'وضح']);

function normalize(text) {
  return String(text ?? '')
    .normalize('NFKC')
    .toLowerCase()
    .replace(AR_DIACRITICS, '')
    .replace(/[أإآٱ]/g, 'ا')
    .replace(/ى/g, 'ي')
    .replace(/ة/g, 'ه')
    .replace(/ؤ/g, 'و')
    .replace(/ئ/g, 'ي')
    .replace(/[^\p{L}\p{N}]+/gu, ' ')
    .trim();
}

function tokenize(text, keepStop = false) {
  const tokens = normalize(text).split(/\s+/).filter(Boolean);
  // Light Arabic suffix stripping so "المناطق" matches "مناطق" and "السكنية" matches "سكن".
  const out = [];
  for (const raw of tokens) {
    if (raw.length < 2) continue;
    if (!keepStop && STOPWORDS.has(raw)) continue;
    let token = raw.replace(/^و(?=.{4,})/u, '').replace(/^ال/, '');
    if (token.length > 4) token = token.replace(/(ات|ون|ين|ية|يه|ه)$/u, '');
    if (!token || (!keepStop && STOPWORDS.has(token))) continue;
    out.push(token);
  }
  return out;
}

function expandQuery(query) {
  const base = tokenize(query);
  const extra = [];
  const normalized = normalize(query);
  for (const [word, words] of Object.entries(EXPANSIONS)) {
    const key = normalize(word);
    if (normalized.includes(key)) extra.push(...words.map((w) => tokenize(w)).flat());
  }
  // Colloquial "ليش" / "لميه" and "why" style questions.
  if (/لماذا|ليش|ليه|سبب|why/.test(normalized)) extra.push('اختيار', 'معايير', 'شروط', 'سبب');
  return [...base, ...extra];
}

const CHUNK_INDEX = CHUNKS.map((chunk, index) => {
  const textTokens = tokenize(chunk.title + ' ' + chunk.text + ' ' + chunk.keywords.join(' '));
  const keywords = chunk.keywords.flatMap((word) => tokenize(word));
  const termFreq = new Map();
  for (const token of textTokens) termFreq.set(token, (termFreq.get(token) || 0) + 1);
  return {
    index,
    chunk,
    keywords: new Set(keywords),
    termFreq,
    length: textTokens.length,
  };
});
const AVG_LEN = CHUNK_INDEX.reduce((sum, entry) => sum + entry.length, 0) / CHUNK_INDEX.length;
const DOC_FREQ = new Map();
for (const entry of CHUNK_INDEX) {
  for (const term of entry.termFreq.keys()) DOC_FREQ.set(term, (DOC_FREQ.get(term) || 0) + 1);
}

export function searchKnowledge(query, limit = 5) {
  const raw = String(query ?? '').trim();
  const terms = expandQuery(raw);
  if (!terms.length) return { query: raw, expanded: [], matches: [] };
  const unique = [...new Set(terms)];
  const wanted = new Set(unique);
  const scored = CHUNK_INDEX.map((entry) => {
    let score = 0;
    for (const term of unique) {
      const tf = entry.termFreq.get(term) || 0;
      const keywordHit = entry.keywords.has(term);
      if (!tf && !keywordHit) {
        // Prefix match for Arabic variants (e.g. "سكن" matches "سكنية").
        let partial = 0;
        for (const token of entry.termFreq.keys()) {
          if (token.length >= 3 && (token.startsWith(term) || term.startsWith(token))) { partial = 1; break; }
        }
        if (!partial) continue;
        score += 0.6;
        continue;
      }
      const df = DOC_FREQ.get(term) || 0;
      const idf = Math.log(1 + (CHUNK_INDEX.length - df + 0.5) / (df + 0.5));
      const k1 = 1.2, b = 0.75;
      if (tf) score += idf * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * entry.length / AVG_LEN));
      if (keywordHit) score += 1.6 * idf;
    }
    // Small boost when the question is about site selection/why and the chunk is the criteria summary.
    if (entry.chunk.id === 'selection-summary' && /لماذا|ليش|ليه|سبب|اختيار|why|criteria/.test(normalize(raw))) score += 1.5;
    if (entry.chunk.id === 'nablus-context' && /نابلس|nablus/.test(normalize(raw))) score += 0.8;
    return { entry, score };
  }).filter((item) => item.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, limit);

  return {
    query: raw,
    expanded: [...wanted],
    matches: scored.map(({ entry, score }) => ({
      id: entry.chunk.id,
      title: entry.chunk.title,
      category: entry.chunk.category,
      text: entry.chunk.text,
      score: Number(score.toFixed(3)),
      sources: entry.chunk.sourceIds.map((id) => ({
        id,
        title: SOURCES[id].title,
        short: SOURCES[id].short,
        org: SOURCES[id].org,
        year: SOURCES[id].year,
        type: SOURCES[id].type,
        url: SOURCES[id].url,
      })),
    })),
  };
}

export function knowledgeCatalogue() {
  return {
    sources: Object.entries(SOURCES).map(([id, source]) => ({ id, ...source })),
    chunks: CHUNKS.map(({ id, title, category, sourceIds }) => ({ id, title, category, sources: sourceIds })),
    retrieval: 'BM25 with Arabic normalization, light stemming and query expansion',
  };
}

// Context block for the LLM. Keeps the source names next to each excerpt.
export function knowledgeContext(query, limit = 6) {
  const result = searchKnowledge(query, limit);
  if (!result.matches.length) return { text: '', matches: [] };
  const text = result.matches.map((match, index) => {
    const refs = match.sources.map((source) => source.short + ' - ' + source.url).join(' | ');
    return '[' + (index + 1) + '] ' + match.title + '\n' + match.text + '\nالمصدر: ' + refs;
  }).join('\n\n');
  return { text, matches: result.matches };
}
