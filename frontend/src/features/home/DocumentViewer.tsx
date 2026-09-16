import { useLoadedDocs } from "@/context/LoadedDocsContext";
import { useOpenDoc } from "@/context/OpenFileContext";
import { X } from "lucide-react";

export const DocumentViewer = () => {
  const { openDoc, setOpenDoc } = useOpenDoc();
  const { loadedDocs, setLoadedDocs } = useLoadedDocs();

  return loadedDocs?.length ? (
    <div>
      <ul className="box">
        {loadedDocs.map((doc) => (
          <li key={doc.id} onClick={() => setOpenDoc(doc)}>
            <p>{doc.name}</p>

            <X
              onClick={(event) => {
                event.stopPropagation();
                const newDocs = loadedDocs.filter((d) => d.id !== doc.id);

                setLoadedDocs(newDocs);

                if (doc.id === openDoc?.id) setOpenDoc(newDocs.at(-1));
              }}
            />
          </li>
        ))}
      </ul>

      {openDoc && (
        <div className="box">
          <p>{openDoc.id}</p>
          <p>{openDoc.name}</p>
        </div>
      )}
    </div>
  ) : (
    <div>no open docs</div>
  );
};
