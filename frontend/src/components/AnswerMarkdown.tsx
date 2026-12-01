import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

export default function AnswerMarkdown({ content }: { content: string }) {
  return <ReactMarkdown
    remarkPlugins={[remarkGfm]}
    skipHtml
    disallowedElements={['img']}
    urlTransform={url => {
      try {
        const protocol = new URL(url).protocol;
        return ['http:', 'https:', 'mailto:'].includes(protocol) ? url : '';
      } catch {
        return '';
      }
    }}
    components={{
      a: ({ href, children }) => href
        ? <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
        : <span>{children}</span>,
    }}
  >{content}</ReactMarkdown>;
}
