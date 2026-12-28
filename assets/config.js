/* Public config. Prices are display values; real charging happens at Whop / Paystack. */
window.CP={
 brand:'clearpath',
 support:'hello@clearpath.click',
 tiers:{
  ebook :{name:'The Ebook',price:5,   next:'bundle', desc:'Nobody\u2019s Watching Yet: the YouTube monetization ebook'},
  bundle:{name:'Ebook + Video Course',price:25,next:'vip',desc:'The ebook and the 8-lesson Faceless Channel Launch Course'},
  course:{name:'Video Course Only',price:35,next:'vip',desc:'The 8-lesson Faceless Channel Launch Course'},
  vip   :{name:'All-Access + Group',price:200,next:null,desc:'Ebook, video course and the private group channel'},
  up_bundle:{name:'Upgrade to Ebook + Course',price:20,upgradeOf:'bundle',desc:'Add the 8-lesson course to your ebook'},
  up_vip:{name:'Upgrade to All-Access',price:175,upgradeOf:'vip',desc:'Add the private group to your ebook and course'},
  up_vip_course:{name:'Upgrade to All-Access',price:165,upgradeOf:'vip',desc:'Add the ebook and private group to your course'}
 },
 api:'/api'   /* serverless functions (see /api). If missing, pages run in demo mode. */
};
