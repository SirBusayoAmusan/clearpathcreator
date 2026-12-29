/* Public config. Prices are display values; real charging happens at Whop / Paystack. */
window.CP={
 brand:'clearpath',
 support:'info@clearpath.click',
 tiers:{
  ebook :{name:'The Ebook',price:5,   next:'bundle', desc:'Nobody\u2019s Watching Yet: the YouTube monetization ebook'},
  bundle:{name:'Faceless YouTube Starter Bundle',price:25,next:'vip',desc:'Ebook, 8-lesson video course, a bonus lesson on running more than one channel, prompts, checklists and your first video action plan'},
  vip   :{name:'All-Access + Group',price:200,next:null,desc:'The full Starter Bundle plus the private group'},
  up_bundle:{name:'Upgrade to the Starter Bundle',price:20,upgradeOf:'bundle',desc:'Add the 8-lesson course, the multi-channel bonus lesson, prompts and checklists to your ebook'},
  test:{name:'Checkout test (not for sale)',price:0.08,next:'vip',desc:'Internal payment test'},
  up_vip:{name:'Upgrade to All-Access',price:175,upgradeOf:'vip',desc:'Add the private group to your ebook and course'}
 },
 api:'/api'   /* serverless functions (see /api). If missing, pages run in demo mode. */
};
