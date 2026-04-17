const fs = require('fs');
const html = fs.readFileSync('/home/chatapp/public_html/web/chat.html', 'utf8');

const modalTags = html.match(/id="([^"]+)"\s+class="drawer-overlay"/g);
console.log(modalTags);
